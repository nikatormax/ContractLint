from io import BytesIO
import os
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from docx import Document
import pytest
from PySide6.QtWidgets import QApplication

from contractlint.analyzer import analyze_contract
from contractlint.anonymize import anonymize, deanonymize
from contractlint.blocks import compare_blocks
from contractlint.checks import valid_bank_account
from contractlint.compare import protocol_pdf, protocol_xlsx, summarize_terms
from contractlint.desktop import Window
from contractlint.extract import extract_text
from contractlint.history import History
from contractlint.profiles import dump_profile, load_profile
from contractlint.word_comments import annotate_docx


def test_docx_nested_table_and_autonumbering():
    doc = Document()
    doc.add_paragraph("Предмет договора", style="List Number")
    outer = doc.add_table(rows=1, cols=2)
    outer.cell(0, 0).text = "Позиция 1"
    inner = outer.cell(0, 1).add_table(rows=1, cols=2)
    inner.cell(0, 0).text = "Узел А"
    inner.cell(0, 1).text = "5 шт."
    buf = BytesIO()
    doc.save(buf)

    text = extract_text("nested.docx", buf.getvalue())
    assert "1. Предмет договора" in text
    assert "Узел А | 5 шт." in text


def test_bik_and_bank_account_validation():
    assert valid_bank_account("к/с", "30101810400000000225", "044525225") is True
    assert valid_bank_account("р/с", "40702810900000000000", "044525225") is True
    assert valid_bank_account("р/с", "40702810900000000001", "044525225") is False

    text_ok = "БИК 044525225, р/с 40702810900000000000, к/с 30101810400000000225."
    assert not [x for x in analyze_contract(text_ok) if x["rule_id"] == "identifier"]

    text_bad = "БИК 044525225, р/с 40702810900000000001."
    findings = [x for x in analyze_contract(text_bad) if x["rule_id"] == "identifier"]
    assert any("не соответствует БИК" in f["Замечание"] for f in findings)


def test_advance_and_final_payment_not_flagged_as_conflict():
    text = (
        "Аванс выплачивается в течение 5 рабочих дней после подписания договора. "
        "Окончательный расчёт производится в течение 20 рабочих дней после подписания договора."
    )
    rules = {x["rule_id"] for x in analyze_contract(text)}
    assert "payment_conflict" not in rules


def test_custom_company_profile():
    raw = dump_profile({
        "name": "Тест",
        "max_advance_pct": 20,
        "max_payment_days": 15,
        "min_warranty_months": 24,
        "max_penalty_pct": 0.1,
        "forbid_auto_renewal": True,
        "required_terms": ["конфиденциальность"],
        "forbidden_phrases": ["без права отказа"],
    })
    profile = load_profile(raw)
    contract = (
        "Аванс 50%. Оплата в течение 30 дней. Гарантия 12 месяцев. "
        "Неустойка 0,5%. Договор подлежит автоматическому продлению. Поставка без права отказа."
    )
    ids = {x["rule_id"] for x in analyze_contract(contract, custom_profile=profile)}
    assert {"custom_advance", "custom_payment_days", "custom_warranty", "custom_penalty",
            "custom_renewal", "custom_required", "custom_forbidden"}.issubset(ids)


def test_annex_renumbering_and_term_summary_and_exports():
    old = "1. Цена 100 000 руб. Гарантия 36 месяцев.\nПриложение №1\nКабель | 10"
    new = "1. Цена 120 000 руб. Гарантия 12 месяцев.\nПриложение №2\nКабель | 20"
    changes = compare_blocks(old, new)
    assert any("1→2" in c.annex for c in changes)

    terms = summarize_terms(changes, side="Заказчик")
    assert any(t[0] == "Цена" and t[1] == "100 000 руб." and t[2] == "120 000 руб." for t in terms)
    assert any(t[0] == "Гарантия" for t in terms)

    pdf_bytes = protocol_pdf(changes, "v1.docx", "v2.docx")
    assert pdf_bytes.startswith(b"%PDF")

    xlsx_bytes = protocol_xlsx(changes, "v1.docx", "v2.docx")
    with zipfile.ZipFile(BytesIO(xlsx_bytes)) as z:
        assert "xl/worksheets/sheet1.xml" in z.namelist()


def test_anonymize_and_deanonymize():
    src = 'ООО «Ромашка», ИНН 7707083893, директор Иванов Иван Иванович, тел. +7 (999) 123-45-67, info@romashka.ru. ООО «Ромашка» обязуется...'
    masked, mapping = anonymize(src)
    assert "ООО «Ромашка»" not in masked
    assert "7707083893" not in masked
    assert "info@romashka.ru" not in masked
    assert masked.count("[ОРГАНИЗАЦИЯ_1]") == 2
    assert deanonymize(masked, mapping) == src


def test_encrypted_history(tmp_path):
    db_path = tmp_path / "enc.sqlite3"
    h = History(db_path, passphrase="secret-password")
    key = h.save("secret-name.txt", "Секретный договор", "Общий", "Обе стороны", [{"rule_id": "x"}])
    raw_bytes = db_path.read_bytes()
    assert b"secret-name.txt" not in raw_bytes
    assert "Секретный договор".encode("utf-8") not in raw_bytes
    assert h.is_encrypted(key)
    assert h.entries()[0][2] == "🔒 secret-name.txt"
    assert h.read(key)[:2] == ("secret-name.txt", "Секретный договор")

    locked = History(db_path)
    assert locked.entries()[0][2] == "🔒 [Зашифровано]"
    with pytest.raises(ValueError):
        locked.read(key)

    wrong = History(db_path, passphrase="wrong-password")
    assert wrong.entries()[0][2] == "🔒 [Зашифровано]"
    with pytest.raises(ValueError):
        wrong.read(key)


def test_desktop_encrypted_history_roundtrip(tmp_path):
    from unittest.mock import patch
    from PySide6.QtWidgets import QInputDialog

    app = QApplication.instance() or QApplication([])
    db_path = tmp_path / "ui_enc.sqlite3"
    w1 = Window(History(db_path))
    w1.opened("confidential.txt", "Цена договора 100 000 руб.")
    w1.encrypt_history.setChecked(True)
    with patch.object(QInputDialog, "getText", return_value=("strong-pass", True)):
        w1.save()
    w1.close()

    w2 = Window(History(db_path))
    assert "[Зашифровано]" in w2.saved.item(0).text()
    with patch.object(QInputDialog, "getText", return_value=("strong-pass", True)):
        w2.restore(w2.saved.item(0))
    assert w2.name == "confidential.txt"
    assert "100 000" in w2.body
    assert "confidential.txt" in w2.saved.item(0).text()
    w2.close()
    app.processEvents()


def test_profile_avoids_onetime_fine_and_delivery_day_false_positives():
    profile = load_profile(dump_profile({
        "max_payment_days": 30,
        "max_penalty_pct": 0.1,
    }))
    contract = (
        "Оплата в течение 10 дней, а поставка товара в течение 45 дней. "
        "После оплаты доставка за 60 дней. "
        "За нарушение условий взимается единовременный штраф 5% от цены договора."
    )
    ids = {x["rule_id"] for x in analyze_contract(contract, custom_profile=profile)}
    assert "custom_payment_days" not in ids
    assert "custom_penalty" not in ids


def test_annotate_docx_comments():
    doc = Document()
    doc.add_paragraph("Оплата по счёту.")
    buf = BytesIO()
    doc.save(buf)

    rows = analyze_contract("Оплата по счёту.")
    out = annotate_docx(buf.getvalue(), rows)
    annotated = Document(BytesIO(out))
    assert len(annotated.comments) >= 1


def test_desktop_search_filters_findings(tmp_path):
    app = QApplication.instance() or QApplication([])
    w = Window(History(tmp_path / "history.db"))
    w.opened("test.txt", "Оплата по счёту.")
    total = w.listing.count()
    assert total > 1
    w.search.setText("Срок оплаты")
    assert w.listing.count() == 1
    w.close()
    app.processEvents()
