"""Compare extracted paragraphs and export a draft for human review."""
from difflib import SequenceMatcher
from html import escape
from io import BytesIO
from .blocks import Change, compare_blocks
import re

from docx import Document


def compare(before, after):
    """Preserve the public list-of-pairs API."""
    return [(change.old, change.new) for change in compare_blocks(before, after)]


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
    doc.add_paragraph("Автоматическое сопоставление фрагментов. Проверьте соответствие пунктов и заполните решение сторон.")
    table = doc.add_table(rows=1, cols=3)
    table.style = "Table Grid"
    for cell, label in zip(table.rows[0].cells, ("Было", "Предлагается", "Решение сторон")):
        cell.text = label
    for entry in changes:
        change = entry if isinstance(entry, Change) else Change(*entry)
        old, new = change.old, change.new
        cells = table.add_row().cells
        cells[0].text = old or "Добавление"
        cells[1].text = new or "Исключить"
        if change.label():
            cells[1].add_paragraph().add_run(change.label()).italic = True
    data = BytesIO()
    doc.save(data)
    return data.getvalue()
