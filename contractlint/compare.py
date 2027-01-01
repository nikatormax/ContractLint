"""Compare extracted paragraphs and export a draft for human review."""
from difflib import SequenceMatcher
from html import escape
from io import BytesIO
from itertools import zip_longest
import re

from docx import Document


def compare(before, after):
    def lines(text):
        return [" ".join(line.split()) for line in text.splitlines() if line.strip()]

    a, b = lines(before), lines(after)
    changes = []
    for kind, i, j, k, m in SequenceMatcher(None, a, b).get_opcodes():
        if kind == "equal":
            continue
        for old, new in zip_longest(a[i:j], b[k:m], fillvalue=""):
            changes.append((old, new))
    return changes


def highlight(old, new):
    if not old or not new or len(old) + len(new) > 4000:
        return escape(old), escape(new)
    a, b = [re.findall(r"\w+|\s+|[^\w\s]", line) for line in (old, new)]
    left, right = [], []
    for tag, i, j, k, m in SequenceMatcher(None, a, b).get_opcodes():
        for out, words in ((left, a[i:j]), (right, b[k:m])):
            value = escape("".join(words))
            out.append(value if tag == "equal" or not value else f"<mark>{value}</mark>")
    return "".join(left), "".join(right)


def protocol(changes, before, after):
    doc = Document()
    doc.add_heading("Протокол разногласий · проект", level=1)
    doc.add_paragraph(f"Исходная редакция — {before}\nПредложенная редакция — {after}")
    doc.add_paragraph("Автоматическое сопоставление строк. Проверьте соответствие пунктов и заполните решение сторон.")
    table = doc.add_table(rows=1, cols=3)
    table.style = "Table Grid"
    for cell, label in zip(table.rows[0].cells, ("Было", "Предлагается", "Решение сторон")):
        cell.text = label
    for old, new in changes:
        cells = table.add_row().cells
        cells[0].text = old or "Добавление"
        cells[1].text = new or "Исключить"
    data = BytesIO()
    doc.save(data)
    return data.getvalue()
