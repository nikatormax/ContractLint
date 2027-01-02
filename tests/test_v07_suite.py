from io import BytesIO
import json
import os
from pathlib import Path
from unittest.mock import patch
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from pypdf import PdfWriter
import pytest
from PySide6.QtWidgets import QApplication, QInputDialog

from contractlint import __version__
from contractlint.analyzer import analyze_contract
from contractlint.batch import review_batch
from contractlint.desktop import Window
from contractlint.docset import check_document_set
from contractlint.extract import extract_text
from contractlint.history import History
from contractlint.passport import calculate_penalty, export_passport, extract_passport
from contractlint.word_comments import export_track_changes_docx


def test_single_version_source():
    assert __version__ == "0.7.0"
    setup_cs = (Path(__file__).resolve().parents[1] / "packaging" / "Setup.cs").read_text(encoding="utf-8")
    assert "__CONTRACTLINT_VERSION__" in setup_cs


def test_track_changes_details_and_existing_word_comments():
    doc = Document()
    p = doc.add_paragraph("4.26. Срок замены: ")
    del_el = OxmlElement("w:del")
    del_el.set(qn("w:author"), "Юрист Поставщика")
    del_el.set(qn("w:date"), "2026-12-16T10:30:00Z")
    del_r = OxmlElement("w:r")
    del_t = OxmlElement("w:delText")
    del_t.text = "30 календарных"
    del_r.append(del_t)
    del_el.append(del_r)
    p._p.append(del_el)

    ins_el = OxmlElement("w:ins")
    ins_el.set(qn("w:author"), "Юрист Поставщика")
    ins_el.set(qn("w:date"), "2026-12-16T10:30:00Z")
    ins_r = OxmlElement("w:r")
    ins_t = OxmlElement("w:t")
    ins_t.text = "50 рабочих"
    ins_r.append(ins_t)
    ins_el.append(ins_r)
    p._p.append(ins_el)
    p.add_run(" дней.")

    p2 = doc.add_paragraph("3.2. Оплата производится по счёту.")
    doc.add_comment(runs=p2.runs, text="Согласовать с финдиректором!", author="Иванов")

    buf = BytesIO()
    doc.save(buf)
    text = extract_text("annotated.docx", buf.getvalue())
    findings = analyze_contract(text)

    tc = next(f for f in findings if f["rule_id"] == "track_changes")
    assert "-«30 календарных»" in tc["Замечание"]
    assert "+«50 рабочих»" in tc["Замечание"]
    assert "Юрист Поставщика" in tc["Замечание"]
    assert "2026-12-16" in tc["Замечание"]

    wc = next(f for f in findings if f["rule_id"] == "word_comment")
    assert "Иванов" in wc["Замечание"]
    assert "Согласовать с финдиректором!" in wc["Замечание"]


def test_table_arithmetic_verification():
    valid_table = (
        "№ | Наименование товара | Цена, руб. | Кол-во | Стоимость, руб.\n"
        "1 | Кабель силовой | 1 000,00 | 5 | 5 000,00\n"
        "2 | Муфта | 500,00 | 2 | 1 000,00\n"
        "Итого (без НДС): | 6 000,00\n"
        "НДС 20%: | 1 200,00\n"
        "Итого с НДС: | 7 200,00"
    )
    assert not [f for f in analyze_contract(valid_table) if f["rule_id"] == "table_math"]

    bad_table = (
        "№ | Наименование товара | Цена, руб. | Кол-во | Стоимость, руб.\n"
        "1 | Кабель силовой | 1 000,00 | 5 | 5 500,00\n"
        "2 | Муфта | 500,00 | 2 | 1 000,00\n"
        "Итого (без НДС): | 6 000,00\n"
        "НДС 20%: | 1 500,00\n"
        "Итого с НДС: | 8 000,00"
    )
    math_errors = [f for f in analyze_contract(bad_table) if f["rule_id"] == "table_math"]
    assert len(math_errors) == 4


def test_party_asymmetry_and_perspective_severity():
    text = (
        "6.1. Поставщик уплачивает неустойку 0,1% за каждый день просрочки, но не более 10%.\n"
        "6.2. Покупатель уплачивает неустойку 0,1% за каждый день просрочки, но не более 100%.\n"
        "6.10. Покупатель имеет право произвести зачет любых убытков и неустоек в счет причитающейся Поставщику оплаты.\n"
        "12.7. Поставщик возмещает налоговые потери в соответствии со ст. 406.1 ГК РФ.\n"
        "14.9. Поставщик обязуется выплатить Покупателю денежные средства в размере 10% в качестве платы за отказ от договора."
    )
    for_supplier = {f["rule_id"]: f["severity"] for f in analyze_contract(text, side="Исполнитель")}
    for_customer = {f["rule_id"]: f["severity"] for f in analyze_contract(text, side="Заказчик")}

    assert for_supplier["unilateral_setoff"] == "Высокий"
    assert for_customer["unilateral_setoff"] == "Низкий"
    assert for_supplier["tax_indemnity"] == "Высокий"
    assert for_customer["tax_indemnity"] == "Низкий"
    assert for_supplier["termination_fee_asymmetry"] == "Высокий"
    assert for_customer["termination_fee_asymmetry"] == "Низкий"
    assert for_customer["penalty_asymmetry"] == "Высокий"


def test_passport_and_roadmap_penalty_control_calculation():
    # ROADMAP Stage 7 control calculation: 12,000,000 ₽ at 0.1%/day -> 12k, 120k, 360k, 1080k
    for d, expected in [(1, 12_000), (10, 120_000), (30, 360_000), (90, 1_080_000)]:
        res = calculate_penalty(12_000_000, 0.1, d)
        assert res["payable_penalty"] == expected

    capped = calculate_penalty(1_000_000, 0.5, 30, cap_pct=10, grace_days=5)
    assert capped["billable_days"] == 25
    assert capped["raw_penalty"] == 125_000
    assert capped["payable_penalty"] == 100_000
    assert capped["capped"] is True

    text = (
        "ДОГОВОР ПОСТАВКИ № Д1-301444 от «16» декабря 2026 г.\n"
        "ООО «Индастри Порт», в лице генерального директора Гаранина М.Г., действующего на основании Устава, и "
        "АО «Солар-Сервис», ИНН/КПП: 9727075358/772701001.\n"
        "3.3. Общая цена договора составляет 7 576 810 рублей, включая НДС 22%.\n"
        "8.5. Спор передается в Арбитражный суд г. Москвы."
    )
    card = extract_passport(text)
    by_field = {r["Поле"]: r["Значение"] for r in card}
    assert by_field["Номер договора"] == "Д1-301444"
    assert "ООО «Индастри Порт»" in by_field["Стороны"]
    assert "22%" in by_field["НДС"]

    assert json.loads(export_passport(card, "Договор", "json"))["passport"]
    assert export_passport(card, "Договор", "docx").startswith(b"PK")
    assert export_passport(card, "Договор", "xlsx").startswith(b"PK")


def test_document_set_crosscheck_and_addendum_override():
    contract = (
        "ДОГОВОР ПОСТАВКИ № Д-100 от 01.02.2027\n"
        "Поставщик: ИНН 7707083893, р/с 40702810900000000000.\n"
        "Цена с НДС 20%."
    )
    spec = "Спецификация № 1 к договору № Д-100\n1 | Кабель ВВГ | 1000 | 120 | 120000"
    upd = (
        "УПД № 55 к договору № Д-999\n"
        "Поставщик: ИНН 7707083893, р/с 40702810111111111111.\n"
        "НДС 22%.\n1 | Кабель ВВГ | 1000 | 115 | 115000"
    )
    issues = check_document_set([("contract.txt", contract), ("spec.txt", spec), ("upd.txt", upd)])
    ids = {r["rule_id"] for r in issues}
    assert {"set_contract_number", "set_account", "set_vat", "set_quantity"}.issubset(ids)
    qty_issue = next(r for r in issues if r["rule_id"] == "set_quantity")
    assert "120" in qty_issue["Замечание"] and "115" in qty_issue["Замечание"] and "5" in qty_issue["Замечание"]

    # ROADMAP Stage 5 acceptance test: Addendum changed quantity to 115 -> no quantity conflict
    addendum = "Дополнительное соглашение № 1 к договору № Д-100\n1 | Кабель ВВГ | 1000 | 115 | 115000"
    upd_clean = "УПД № 55 к договору № Д-100\n1 | Кабель ВВГ | 1000 | 115 | 115000"
    issues_after_addendum = check_document_set([
        ("contract.txt", contract),
        ("spec.txt", spec),
        ("addendum.txt", addendum),
        ("upd.txt", upd_clean),
    ])
    assert not [r for r in issues_after_addendum if r["rule_id"] == "set_quantity"]


def test_export_track_changes_docx_and_batch_review():
    doc = Document()
    doc.add_paragraph("2.1. Оплата производится по счёту.")
    buf = BytesIO()
    doc.save(buf)
    raw_docx = buf.getvalue()

    rows = analyze_contract("2.1. Оплата производится по счёту.")
    assert any(r["Вариант"] for r in rows)
    tc_docx = export_track_changes_docx(raw_docx, rows)
    reopened = Document(BytesIO(tc_docx))
    xml_blob = reopened.element.xml
    assert "w:ins" in xml_blob and "w:del" in xml_blob

    extracted_after = extract_text("out.docx", tc_docx)
    assert "Заказчик оплачивает [сумму]" in extracted_after

    reg, xlsx_bytes = review_batch([("a.txt", "Оплата по счёту.".encode("utf-8")), ("b.txt", raw_docx)])
    assert len(reg) == 2
    with zipfile.ZipFile(BytesIO(xlsx_bytes)) as z:
        assert "xl/worksheets/sheet1.xml" in z.namelist()


def test_pdf_cancellation_and_desktop_ollama_draft(tmp_path):
    pdf_buf = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    writer.add_blank_page(100, 100)
    writer.write(pdf_buf)

    with pytest.raises(InterruptedError):
        extract_text("big.pdf", pdf_buf.getvalue(), cancel_check=lambda: True)

    app = QApplication.instance() or QApplication([])
    w = Window(History(tmp_path / "h.db"))
    w.opened("c.txt", 'ООО «Ромашка» производит оплату по счёту.')
    target_idx = next(i for i, r in enumerate(w.visible_rows) if r["Фрагмент"])
    w.listing.setCurrentRow(target_idx)
    with patch.object(QInputDialog, "getText", return_value=("local-model", True)), \
         patch("contractlint.desktop.suggest", return_value="Покупатель [ОРГАНИЗАЦИЯ_1] оплачивает в течение 10 рабочих дней.") as mock_sug:
        w.draft_with_ollama()
        sent_row = mock_sug.call_args[0][1]
        assert "ООО «Ромашка»" not in sent_row["Фрагмент"]
        assert "ООО «Ромашка»" in w.visible_rows[target_idx]["Вариант"]
    w.close()
    app.processEvents()
