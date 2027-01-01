from io import BytesIO
from pathlib import Path

from docx import Document
import pytest
from streamlit.testing.v1 import AppTest

from contractlint.analyzer import analyze_contract
from contractlint.checks import valid_id
from contractlint.compare import compare, highlight, protocol
from contractlint.en import summary


def rules(text):
    rows = analyze_contract(text)
    for row in rows:
        assert all(summary(row))
    return {r["rule_id"] for r in rows}


@pytest.mark.parametrize("label,value", [
    ("инн", "7707083893"), ("инн", "500100732259"),
    ("огрн", "1027700132195"), ("огрнип", "304500116000157"),
])
def test_check_digits(label, value):
    assert valid_id(label, value)
    assert not valid_id(label, value[:-1] + str((int(value[-1])+1) % 10))


@pytest.mark.parametrize("bad,good,key", [
    ("БИК 12345", "БИК 044525225", "identifier"),
    ("р/с 1234", "р/с 40702810900000000001", "identifier"),
    ("ИНН 0000000000", "ИНН 7707083893", "identifier"),
    ("Заказчик: ИНН 1234567890\nЗаказчик: ИНН 1234567891",
     "Заказчик: ИНН 1234567890\nПоставщик: ИНН 1234567891", "party_conflict"),
    ("29.02.2027", "29.02.2028", "invalid_date"),
    ("с 10.03.2027 по 01.03.2027", "с 01.03.2027 по 10.03.2027", "date_order"),
    ("10 000 (пять тысяч) рублей", "10 000 (десять тысяч) рублей", "amount_conflict"),
    ("1 001 100 (один миллион сто) рублей", "1 001 100 (один миллион одна тысяча сто) рублей", "amount_conflict"),
    ("[указать адрес]", "Адрес указан", "placeholder"),
    ("п. 2.1 настоящего договора", "2.1. Цена\nСм. п. 2.1 настоящего договора", "reference"),
    ("Дополнительный платеж", "Оплата за товар", "extra_charge"),
])
def test_checks(bad, good, key):
    assert key in rules(bad)
    assert key not in rules(good)


def test_diff_and_protocol():
    assert compare("А   Б\n", "А Б") == []
    changes = compare("1. Цена 10\n2. Срок\n3. Подпись", "1. Цена 20\n3. Подпись\n4. ИНН")
    assert changes == [("1. Цена 10", "1. Цена 20"), ("2. Срок", ""), ("", "4. ИНН")]
    report = Document(BytesIO(protocol(changes, "a", "b")))
    assert report.tables[0].cell(2, 1).text == "Исключить"
    left, right = highlight("<script> 1", "<script> 2")
    assert "<script>" not in left and "<mark>2</mark>" in right


def test_compare_screen():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=40).run()
    app.checkbox(key="demo").check().run()
    app.checkbox(key="pair").check().run()
    assert not app.exception
    assert any("Изменено 2" in m.value for m in app.markdown)
    app.checkbox(key="demo").uncheck().run()
    assert "second" not in app.session_state
