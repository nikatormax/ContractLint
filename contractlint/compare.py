"""Compare extracted paragraphs and export a draft for human review."""
from difflib import SequenceMatcher
from html import escape
from io import BytesIO
from .blocks import Change, compare_blocks
import re
from xml.sax.saxutils import escape as xml_escape
import zipfile

from docx import Document
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle
from reportlab.lib import colors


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


def _term_value(text, kind):
    if kind == "price":
        m = re.search(r"(\d[\d\s]{0,20}(?:[.,]\d{1,2})?)\s*(?:руб(?:лей|ля|ль)?\.?|₽)", text, re.I)
        return m[0].strip() if m else ""
    if kind == "vat":
        m = re.search(r"(?:без\s+ндс|ндс\s+не\s+облагается|ндс\s+\d+\s*%)", text, re.I)
        return m[0].strip() if m else ""
    if kind == "advance":
        if re.search(r"\b(?:аванс|предоплат)\w*", text, re.I):
            m = re.search(r"\d+(?:[.,]\d+)?\s*%", text)
            return m[0] if m else ""
    if kind == "penalty":
        if re.search(r"\b(?:неустойк|пен[яи]|штраф)\w*", text, re.I):
            m = re.search(r"\d+(?:[.,]\d+)?\s*%", text)
            return m[0] if m else ""
    if kind == "warranty":
        if re.search(r"\bгаранти\w*", text, re.I):
            m = re.search(r"\b\d{1,3}\s+(?:месяц\w*|год\w*|лет)\b", text, re.I)
            return m[0] if m else ""
    if kind == "dispute":
        m = re.search(r"\bарбитражн\w*\s+суд[^.;,]{0,60}", text, re.I)
        return m[0].strip() if m else ""
    return ""


def summarize_terms(changes, side="Обе стороны", english=False):
    """Extract commercial term changes and perspective-aware impact notes."""
    rows = []
    labels = {
        "price": ("Цена", "Price"),
        "vat": ("НДС", "VAT"),
        "advance": ("Аванс", "Advance"),
        "penalty": ("Неустойка", "Penalty"),
        "warranty": ("Гарантия", "Warranty"),
        "dispute": ("Подсудность", "Jurisdiction"),
    }
    for item in changes:
        change = item if isinstance(item, Change) else Change(*item)
        if change.days:
            a, b = change.days
            diff = b - a
            if side == "Исполнитель":
                note = f"Оплата позже на {diff} дн." if diff > 0 else f"Оплата быстрее на {-diff} дн."
            elif side == "Заказчик":
                note = f"Отсрочка больше на {diff} дн." if diff > 0 else f"Срок оплаты короче на {-diff} дн."
            else:
                note = f"Разница {diff:+d} дн."
            rows.append(("Срок оплаты" if not english else "Payment term", f"{a} дн.", f"{b} дн.", note))
        if not change.old or not change.new:
            continue
        for kind, (ru, en) in labels.items():
            v_old = _term_value(change.old, kind)
            v_new = _term_value(change.new, kind)
            if v_old and v_new and v_old.lower() != v_new.lower():
                rows.append((en if english else ru, v_old, v_new, "Условие изменено" if not english else "Term changed"))
    return rows


def protocol_pdf(changes, before, after):
    from pathlib import Path
    paths = ["C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
             "/System/Library/Fonts/Supplemental/Arial.ttf"]
    font = next((p for p in paths if Path(p).exists()), None)
    if not font:
        raise ValueError("Для PDF установите Arial или DejaVu Sans.")
    pdfmetrics.registerFont(TTFont("Review", font))
    body_style = ParagraphStyle("diff_body", fontName="Review", fontSize=9, leading=12)
    head_style = ParagraphStyle("diff_head", fontName="Review", fontSize=13, leading=18, spaceAfter=8, textColor="#006658")
    elements = [
        Paragraph(escape(f"Протокол разногласий · {before} -> {after}"), head_style),
    ]
    data = [[Paragraph("<b>Было</b>", body_style), Paragraph("<b>Предлагается</b>", body_style), Paragraph("<b>Примечание</b>", body_style)]]
    for entry in changes:
        change = entry if isinstance(entry, Change) else Change(*entry)
        data.append([
            Paragraph(escape(change.old or "Добавление"), body_style),
            Paragraph(escape(change.new or "Исключить"), body_style),
            Paragraph(escape(change.label() or ""), body_style),
        ])
    table = Table(data, colWidths=[180, 180, 110], repeatRows=1)
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9eef2")),
    ]))
    elements.append(table)
    buf = BytesIO()
    SimpleDocTemplate(buf).build(elements)
    return buf.getvalue()


def _col_name(idx):
    name = ""
    idx += 1
    while idx:
        idx, rem = divmod(idx - 1, 26)
        name = chr(65 + rem) + name
    return name


def protocol_xlsx(changes, before, after):
    """Export comparison protocol as a minimal OOXML .xlsx workbook without external dependencies."""
    sheet_rows = [
        ["Исходная редакция", before, "Предлагаемая редакция", after],
        ["Было", "Предлагается", "Метка", "Решение сторон"],
    ]
    for entry in changes:
        change = entry if isinstance(entry, Change) else Change(*entry)
        sheet_rows.append([change.old or "Добавление", change.new or "Исключить", change.label() or "", ""])

    row_xml = []
    for r_idx, row in enumerate(sheet_rows, 1):
        cells = []
        for c_idx, val in enumerate(row):
            ref = f"{_col_name(c_idx)}{r_idx}"
            cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{xml_escape(str(val))}</t></is></c>')
        row_xml.append(f'<row r="{r_idx}">{"".join(cells)}</row>')

    sheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(row_xml)}</sheetData></worksheet>'
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '</Types>'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>'
    )
    wb = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Comparison" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '</Relationships>'
    )
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        z.writestr("xl/worksheets/sheet1.xml", sheet)
    return buf.getvalue()
