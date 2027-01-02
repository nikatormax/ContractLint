from io import BytesIO
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from docx import Document
import pytest
from PySide6.QtWidgets import QApplication

from contractlint.analyzer import analyze_contract, clauses
from contractlint.blocks import Block, compare_blocks
from contractlint.desktop import Window
from contractlint.en import summary
from contractlint.extract import extract_text
from contractlint.history import History
from contractlint.report import report


def test_report_empty_csv_and_invalid_format():
    assert report([], "Пустой", "csv") == b""
    with pytest.raises(ValueError):
        report([], "Пустой", "xml")


def test_history_empty_sqlite_file(tmp_path):
    db_path = tmp_path / "reviews.sqlite3"
    db_path.write_bytes(b"")
    history = History(db_path)
    assert history.entries() == []
    history.remove(1)
    with pytest.raises(LookupError):
        history.read(1)


def test_en_summary_fallback_for_unknown_rule():
    assert summary({"rule_id": "custom_rule", "Раздел": "Раздел", "Замечание": "Текст"}) == ("Раздел", "Текст")


def test_desktop_show_review_unknown_profile_and_side(tmp_path):
    app = QApplication.instance() or QApplication([])
    w = Window(History(tmp_path / "history.db"))
    w.show_review("test.txt", "Текст", "Неизвестный", "Другая сторона", [])
    assert w.profile.currentIndex() == 0 and w.side.currentIndex() == 0
    w.close()
    app.processEvents()


def test_extract_utf16_and_docx_merged_multiline_cells():
    assert extract_text("contract.txt", "Договор поставки".encode("utf-16")) == "Договор поставки"

    doc = Document()
    table = doc.add_table(rows=1, cols=3)
    merged = table.cell(0, 0).merge(table.cell(0, 1))
    merged.text = "Товар\nАртикул 1"
    table.cell(0, 2).text = "100 руб."
    buf = BytesIO()
    doc.save(buf)
    lines = extract_text("merged.docx", buf.getvalue()).splitlines()
    assert lines == ["Товар Артикул 1 | 100 руб."]


def test_clauses_abbreviations_and_numbers():
    parsed = list(clauses("1.1. Цена 100 руб. НДС не облагается.\n2027 год считается базовым."))
    assert parsed[0][0] == "1.1"
    assert parsed[0][1] == "1.1. Цена 100 руб. НДС не облагается."
    assert parsed[1][0] == "1.1"


def test_termination_balance_with_intermediate_phrase():
    findings = {x["rule_id"] for x in analyze_contract("Заказчик вправе в любой момент расторгнуть договор.")}
    assert "termination_balance" in findings
    negated = {x["rule_id"] for x in analyze_contract("Заказчик не вправе в любой момент расторгнуть договор.")}
    assert "termination_balance" not in negated


def test_spaced_identifiers_and_signature_placeholder():
    valid_text = "ИНН 7707 083893, р/с 40702 810 9 0000 0000001. Подпись: ____________ / Иванов И.И."
    findings = {x["rule_id"] for x in analyze_contract(valid_text)}
    assert "identifier" not in findings
    assert "placeholder" not in findings

    blank_text = "Адрес: ____________"
    assert "placeholder" in {x["rule_id"] for x in analyze_contract(blank_text)}


def test_blocks_numeric_table_key_and_payment_after_acceptance():
    block = Block("| 1 | 2 |", "|1|2|", "", "", "table")
    assert block.key == "|1|2|"

    changes = compare_blocks(
        "Оплата после приёмки товара производится в течение 10 дней.",
        "Оплата после приёмки товара производится в течение 20 дней.",
    )
    assert len(changes) == 1 and changes[0].days == (10, 20)


def test_desktop_remove_other_history_keeps_open_document(tmp_path):
    from unittest.mock import patch
    from PySide6.QtWidgets import QMessageBox

    app = QApplication.instance() or QApplication([])
    history = History(tmp_path / "history.db")
    history.save("old.txt", "Старый договор", "Общий", "Обе стороны", [])
    w = Window(history)
    w.opened("current.txt", "Текущий договор")
    w.saved.setCurrentRow(0)
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        w.remove()
    assert w.body == "Текущий договор"
    assert not history.entries()
    w.close()
    app.processEvents()


def test_desktop_locate_scoped_to_clause_number(tmp_path):
    app = QApplication.instance() or QApplication([])
    text = "1.1. Оплата по счёту.\n5.2. Оплата по счёту."
    rows = [{
        "rule_id": "payment_deadline",
        "Раздел": "Срок оплаты",
        "severity": "Высокий",
        "Уровень риска": "Высокий",
        "Замечание": "Срок не задан",
        "Рекомендация": "Уточните срок",
        "Фрагмент": "Оплата по счёту.",
        "Пункт": "5.2",
        "Вариант": "",
    }]
    w = Window(History(tmp_path / "history.db"))
    w.show_review("dup.txt", text, "Общий", "Обе стороны", rows)
    sel = w.source.extraSelections()[0]
    assert sel.cursor.selectionStart() > text.index("5.2")
    w.close()
    app.processEvents()

