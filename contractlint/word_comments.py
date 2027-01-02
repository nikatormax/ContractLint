"""Export findings as native Word comments in a copy of an existing DOCX."""
from io import BytesIO
from docx import Document

from .extract import TRACK_CHANGE_TAG, _walk_paragraph_xml


def _iter_paragraphs(doc):
    for p in doc.paragraphs:
        yield p
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    yield p


def annotate_docx(docx_bytes: bytes, rows, author: str = "ContractLint", initials: str = "CL") -> bytes:
    """Return a copy of the DOCX with findings attached as Word comments."""
    doc = Document(BytesIO(docx_bytes))
    paragraphs = list(_iter_paragraphs(doc))
    unmatched = []

    for row in rows:
        quote = (row.get("Фрагмент") or "").strip()
        comment_text = f"[{row.get('severity', '')}] {row.get('Раздел', '')}: {row.get('Замечание', '')}"
        if row.get("Рекомендация"):
            comment_text += f"\nРекомендация: {row['Рекомендация']}"
        if row.get("Вариант"):
            comment_text += f"\nВариант: {row['Вариант']}"

        target = None
        if quote:
            clean_quote = quote.replace(TRACK_CHANGE_TAG, "").strip()
            norm_quote = " ".join(clean_quote.lower().split())
            if norm_quote:
                for p in paragraphs:
                    p_text, _ = _walk_paragraph_xml(p._p)
                    if (p.runs or p._p.findall(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}r")) and norm_quote in " ".join(p_text.lower().split()):
                        target = p
                        break
        if target is not None and target.runs:
            doc.add_comment(runs=target.runs, text=comment_text, author=author, initials=initials)
        else:
            unmatched.append(comment_text)

    if unmatched and paragraphs:
        first_with_runs = next((p for p in paragraphs if p.runs), None)
        if first_with_runs is not None:
            doc.add_comment(
                runs=first_with_runs.runs,
                text="Общие замечания (без привязки к фрагменту):\n\n" + "\n---\n".join(unmatched),
                author=author,
                initials=initials,
            )

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
