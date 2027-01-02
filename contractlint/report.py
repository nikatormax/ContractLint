import csv
import io
from html import escape
from pathlib import Path

from docx import Document
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph


def report(rows, title, fmt):
    if fmt == "csv":
        if not rows:
            return b""
        stream = io.StringIO()
        writer = csv.writer(stream)
        writer.writerow(rows[0])
        for row in rows:
            writer.writerow("'" + str(v) if str(v).lstrip().startswith(("=", "+", "-", "@")) else v
                            for v in row.values())
        return stream.getvalue().encode("utf-8-sig")

    if fmt not in ("docx", "pdf"):
        raise ValueError(f"Неподдерживаемый формат отчёта: {fmt}")

    lines = [(True, "ContractLint · " + title), (False, "Требуется ручная проверка.")]
    for row in rows:
        lines.append((True, row["Раздел"] + " · " + row["severity"]))
        for key in ("Пункт", "Фрагмент", "Замечание", "Рекомендация", "Вариант"):
            if row[key]:
                lines.append((False, f"{key}: {row[key]}"))
    buf = io.BytesIO()
    if fmt == "docx":
        doc = Document()
        for heading, line in lines:
            doc.add_heading(line, level=2) if heading else doc.add_paragraph(line)
        doc.save(buf)
    else:
        paths = ["C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                 "/System/Library/Fonts/Supplemental/Arial.ttf"]
        font = next((p for p in paths if Path(p).exists()), None)
        if not font:
            raise ValueError("Для PDF установите Arial или DejaVu Sans.")
        pdfmetrics.registerFont(TTFont("Review", font))
        styles = [ParagraphStyle("text", fontName="Review", leading=15, spaceAfter=5),
                  ParagraphStyle("title", fontName="Review", fontSize=14, leading=20,
                                 spaceBefore=10, textColor="#006658")]
        SimpleDocTemplate(buf).build([Paragraph(escape(s), styles[h]) for h, s in lines])
    return buf.getvalue()
