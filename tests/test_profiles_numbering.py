from io import BytesIO
import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from docx import Document
import pytest
from PySide6.QtWidgets import QApplication

from contractlint.en import summary
from contractlint.extract import extract_text
from contractlint.desktop import Window
from contractlint.history import History
from contractlint.profiles import load_profile

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _docx_text(doc):
    buf = BytesIO()
    doc.save(buf)
    return extract_text("x.docx", buf.getvalue())


def _list_number_level(doc):
    num_id = str(doc.styles["List Number"]._element.pPr.numPr.numId.val)
    root = doc.part.numbering_part.element
    num = next(n for n in root.iterchildren(W + "num") if n.get(W + "numId") == num_id)
    abstract_id = num.find(W + "abstractNumId").get(W + "val")
    abstract = next(a for a in root.iterchildren(W + "abstractNum") if a.get(W + "abstractNumId") == abstract_id)
    return next(lvl for lvl in abstract.iterchildren(W + "lvl") if lvl.get(W + "ilvl") == "0")


def test_bullets_get_no_number():
    doc = Document()
    doc.add_paragraph("Маркер", style="List Bullet")
    doc.add_paragraph("Ещё маркер", style="List Bullet")
    assert _docx_text(doc).splitlines() == ["Маркер", "Ещё маркер"]


@pytest.mark.parametrize("fmt,template,expected", [
    ("russianLower", "%1)", ["а) Первый", "б) Второй"]),
    ("upperRoman", "%1.", ["I. Первый", "II. Второй"]),
])
def test_list_format_matches_word(fmt, template, expected):
    doc = Document()
    level = _list_number_level(doc)
    level.find(W + "numFmt").set(W + "val", fmt)
    level.find(W + "lvlText").set(W + "val", template)
    doc.add_paragraph("Первый", style="List Number")
    doc.add_paragraph("Второй", style="List Number")
    assert _docx_text(doc).splitlines() == expected


@pytest.mark.parametrize("raw", [
    '{"max_advance_pct": "тридцать"}',
    '{"required_terms": "конфиденциальность"}',
    '{"forbid_auto_renewal": "да"}',
    '[1, 2]',
])
def test_invalid_profile_rejected(raw):
    with pytest.raises(ValueError):
        load_profile(raw)


def test_example_profile_is_valid():
    path = Path(__file__).resolve().parents[1] / "examples" / "company-profile.json"
    assert load_profile(path.read_text(encoding="utf-8"))["name"]


def test_desktop_company_profile(tmp_path):
    app = QApplication.instance() or QApplication([])
    w = Window(History(tmp_path / "history.db"))
    w.opened("t.txt", "Аванс 50%. Оплата в течение 10 дней после подписания акта.")
    assert not any(r["rule_id"].startswith("custom_") for r in w.rows)

    w.set_profile(load_profile(json.dumps({"name": "Тест", "max_advance_pct": 30})))
    assert any(r["rule_id"] == "custom_advance" for r in w.rows)
    assert "Тест" in w.profile_note.text()

    w.set_profile(None)
    assert not any(r["rule_id"].startswith("custom_") for r in w.rows)
    assert not w.profile_note.text()
    w.close()
    app.processEvents()


def test_english_summary_for_profile_findings():
    row = {"rule_id": "custom_required", "Раздел": "Корпоративный профиль",
           "Замечание": "Не найдено обязательное условие профиля: «конфиденциальность»."}
    title, message = summary(row)
    assert title == "Company profile: required term"
    assert message.endswith("«конфиденциальность»")
