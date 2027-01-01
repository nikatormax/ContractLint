from io import BytesIO
from pathlib import Path
from unittest.mock import patch
import pytest
from docx import Document
from pypdf import PdfWriter

from contractlint.analyzer import analyze_contract, detect_type
from contractlint.extract import extract_text
from contractlint.report import report
from contractlint.local import suggest


def checks(text, **options):
    return {x["rule_id"]: x for x in analyze_contract(text, **options)}


@pytest.mark.parametrize("phrase", ["не вправе", "не имеет права", "вправе не"])
def test_negation(phrase):
    assert "termination_balance" not in checks(f"Заказчик {phrase} расторгнуть договор.")


def test_both_parties():
    assert "termination_balance" not in checks(
        "Заказчик вправе расторгнуть договор. Подрядчик вправе отказаться от договора.")


def test_context():
    rows = checks("2.3. Оплата по счёту. Поставка в течение 10 рабочих дней. НДС 20%. Штраф за просрочку.")
    assert rows["payment_deadline"]["Фрагмент"] == "2.3. Оплата по счёту."
    assert rows["payment_deadline"]["Пункт"] == "2.3"
    assert "penalty_amount" in rows
    assert "penalty_amount" not in checks("Штраф 0,5% от суммы.")


def test_conflicting_deadlines():
    line = "Оплата в течение {} дней после подписания акта."
    assert "payment_conflict" in checks(line.format(5) + " " + line.format(7))
    assert "payment_conflict" not in checks(line.format(5) + " " + line.format(5))


@pytest.mark.parametrize("title,kind", [("Договор поставки", "Поставка"), ("Аренда", "Аренда"),
                                         ("Договор подряда", "Подряд"), ("Оказание услуг", "Услуги")])
def test_profile(title, kind):
    assert detect_type(title) == kind
    assert checks(title, profile="Авто")["profile"]["Раздел"] == kind


def test_side():
    text = "Заказчик вправе расторгнуть договор."
    assert checks(text, side="Исполнитель")["termination_balance"]["severity"] == "Высокий"
    assert checks(text, side="Заказчик")["termination_balance"]["severity"] == "Средний"


def test_table_order():
    doc = Document()
    doc.add_paragraph("До")
    doc.add_table(rows=1, cols=1).cell(0, 0).text = "Цена"
    doc.add_paragraph("После")
    buf = BytesIO()
    doc.save(buf)
    assert extract_text("x.docx", buf.getvalue()).splitlines() == ["До", "Цена", "После"]


def test_encoding():
    assert extract_text("x.TXT", "Договор".encode("cp1251")) == "Договор"


def test_scan():
    buf = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    writer.write(buf)
    with patch("contractlint.extract.read_scan", return_value="Скан") as scan:
        assert "без текста" in extract_text("x.pdf", buf.getvalue())
        scan.assert_not_called()
        assert extract_text("x.pdf", buf.getvalue(), True) == "Скан"


@pytest.mark.parametrize("fmt", ["pdf", "docx", "csv"])
def test_export(fmt):
    data = report(analyze_contract("Оплата по счёту."), "Договор", fmt)
    result = data.decode("utf-8-sig") if fmt == "csv" else extract_text("x." + fmt, data)
    assert "Срок оплаты" in result
    assert "Оплата по счёту." in result


def test_ollama():
    with patch("contractlint.local.http.client.HTTPConnection") as connect:
        response = connect.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"response":"draft"}'
        assert suggest("test", {}) == "draft"
        connect.assert_called_once_with("127.0.0.1", 11434, timeout=90)


def test_app():
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=40).run()
    assert not app.exception
    app.checkbox[0].check().run()
    assert not app.exception and app.metric
    app.checkbox[0].uncheck().run()
    assert not app.metric and not app.exception


def test_english_review():
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=40).run()
    app.checkbox(key="demo").check().run()
    app.sidebar.selectbox[0].select("English").run()
    assert not app.exception
    assert "Conflicting deadlines" in [header.value for header in app.subheader]
    assert app.metric[0].label == "Total findings"


def test_examples():
    root = Path(__file__).resolve().parents[1] / "examples"
    assert "payment_conflict" in checks((root / "services.txt").read_text(encoding="utf8"))
    assert not checks((root / "supply.txt").read_text(encoding="utf8"), profile="Авто")
