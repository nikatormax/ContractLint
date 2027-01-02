from io import BytesIO

from docx import Document

from contractlint.blocks import compare_blocks
from contractlint.compare import compare, highlight, protocol
from contractlint.extract import extract_text


def test_payment_moved_renumbered_and_changed():
    before = "1. Предмет\n2. Оплата в течение 10 дней.\n3. Гарантия 36 месяцев."
    after = "1. Предмет\n3. Гарантия 36 месяцев.\n4.12. Оплата в течение 60 дней."
    change, = compare_blocks(before, after)
    assert change.renumbered and change.moved
    assert change.days == (10, 60)
    assert "10 → 60 (+50)" in change.label()
    assert "Moved" in change.label(True)
    assert compare(before, after) == [(change.old, change.new)]
    left, right = highlight(change.old, change.new)
    assert "<mark>10</mark>" in left and "<mark>60</mark>" in right
    doc = Document(BytesIO(protocol([change], "old", "new")))
    cells = doc.tables[0].rows[1].cells
    assert cells[0].text == "2. Оплата в течение 10 дней."
    assert cells[1].text.startswith("4.12. Оплата в течение 60 дней.")
    assert change.label() in cells[1].text
    assert cells[2].text == ""


def test_whitespace_and_wrap():
    assert compare("1.2. Оплата в течение\n10 дней.", "1.2)  Оплата в течение 10  дней.") == []


def test_insert_does_not_move_following_clauses():
    changes = compare_blocks("1. Срок\n2. Цена", "1. Срок\n2. Доставка\n3. Цена")
    assert len(changes) == 2 and not any(c.moved for c in changes)
    assert changes[0].renumbered and not changes[1].old


def test_unrelated_replacement_and_duplicates():
    assert compare("1. Аванс", "1. Подсудность") == [("1. Аванс", ""), ("", "1. Подсудность")]
    assert compare("1. Цена\n2. Цена", "2. Цена") == [("1. Цена", "")]


def test_no_inferred_delta_for_incompatible_or_multiple_periods():
    assert not compare_blocks("Оплата 10 рабочих дней", "Оплата 20 календарных дней")[0].days
    assert not compare_blocks("Оплата 10 дней и 15 дней", "Оплата 10 дней и 20 дней")[0].days
    assert not compare_blocks("После оплаты поставка за 10 дней", "После оплаты поставка за 20 дней")[0].days


def test_docx_tables_in_separate_annexes():
    def make(values):
        doc = Document()
        for n, qty in enumerate(values, 1):
            doc.add_paragraph(f"Приложение №{n}")
            table = doc.add_table(rows=1, cols=2)
            table.cell(0, 0).text = "Кабель"
            table.cell(0, 1).text = str(qty)
        data = BytesIO()
        doc.save(data)
        return extract_text("test.docx", data.getvalue())

    first, second = compare_blocks(make([10, 20]), make([20, 10]))
    assert first.annex == "1" and first.old == "Кабель | 10" and first.new == "Кабель | 20"
    assert second.annex == "2" and second.new == "Кабель | 10"


def test_table_row_order_and_format():
    assert not compare("Код | Цена", "Код|Цена")
    changes = compare_blocks("Стол | 10\nСтул | 5", "Стул | 6\nСтол | 10")
    change, = changes
    assert change.moved and change.old == "Стул | 5" and change.new == "Стул | 6"


def test_similar_deadlines_are_not_the_same_obligation():
    old = "1. Срок оплаты составляет 10 календарных дней."
    new = "1. Срок поставки составляет 10 календарных дней."
    assert compare(old, new) == [(old, ""), ("", new)]


def test_renumbered_without_move():
    change, = compare_blocks("1. Предмет\n2. Оплата 10 дней", "1. Предмет\n8. Оплата 10 дней")
    assert change.renumbered and not change.moved and not change.days
