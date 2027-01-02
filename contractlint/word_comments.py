"""Export findings as native Word comments or OOXML Track Changes in a copy of a DOCX."""
from copy import deepcopy
from datetime import datetime, timezone
from io import BytesIO

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from .extract import META_TAG_RE, _walk_paragraph_xml

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _iter_paragraphs(doc):
    for p in doc.paragraphs:
        yield p
    for table in doc.tables:
        for row in table.rows:
            seen = set()
            for cell in row.cells:
                if cell._tc not in seen:
                    seen.add(cell._tc)
                    for p in cell.paragraphs:
                        yield p


def _find_target_paragraph(paragraphs, quote: str):
    if not quote:
        return None
    clean_quote = META_TAG_RE.sub("", quote).strip()
    norm_quote = " ".join(clean_quote.lower().split())
    if not norm_quote:
        return None
    for p in paragraphs:
        p_text = _walk_paragraph_xml(p._p)[0]
        if p.runs and norm_quote in " ".join(p_text.lower().split()):
            return p
    return None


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

        target = _find_target_paragraph(paragraphs, quote)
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


def _next_rev_id(doc) -> int:
    max_id = 0
    for el in doc.element.iter():
        raw_id = el.get(_W + "id")
        if raw_id and raw_id.isdigit():
            max_id = max(max_id, int(raw_id))
    return max_id + 1


def export_track_changes_docx(
    docx_bytes: bytes,
    rows,
    author: str = "ContractLint",
    initials: str = "CL",
) -> bytes:
    """Export a copy of the DOCX with suggested redactions as OOXML Track Changes (<w:del>/<w:ins>)
    and remaining findings as native Word comments."""
    doc = Document(BytesIO(docx_bytes))
    paragraphs = list(_iter_paragraphs(doc))
    rev_id = _next_rev_id(doc)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    edited_paragraphs = set()
    comment_rows = []

    for row in rows:
        draft = (row.get("Вариант") or "").strip()
        quote = (row.get("Фрагмент") or "").strip()
        target = _find_target_paragraph(paragraphs, quote) if draft else None

        if draft and target is not None and id(target._p) not in edited_paragraphs:
            edited_paragraphs.add(id(target._p))
            direct_runs = [child for child in list(target._p) if child.tag == _W + "r"]
            if not direct_runs:
                comment_rows.append(row)
                continue

            sample_rPr = direct_runs[0].find(_W + "rPr")

            # Wrap existing direct runs (without comment references) into <w:del>
            del_el = OxmlElement("w:del")
            del_el.set(qn("w:id"), str(rev_id))
            del_el.set(qn("w:author"), author)
            del_el.set(qn("w:date"), stamp)
            rev_id += 1

            moved_any = False
            for r in direct_runs:
                if r.find(_W + "commentReference") is not None:
                    continue
                for t in r.findall(_W + "t"):
                    t.tag = _W + "delText"
                    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                target._p.remove(r)
                del_el.append(r)
                moved_any = True

            if moved_any:
                target._p.append(del_el)

            # Append <w:ins> with the suggested clause wording preserving run formatting
            ins_el = OxmlElement("w:ins")
            ins_el.set(qn("w:id"), str(rev_id))
            ins_el.set(qn("w:author"), author)
            ins_el.set(qn("w:date"), stamp)
            rev_id += 1

            ins_r = OxmlElement("w:r")
            if sample_rPr is not None:
                ins_r.append(deepcopy(sample_rPr))
            ins_t = OxmlElement("w:t")
            ins_t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            prefix = f"{row['Пункт']}. " if row.get("Пункт") and not draft.startswith(str(row["Пункт"])) else ""
            ins_t.text = prefix + draft
            ins_r.append(ins_t)
            ins_el.append(ins_r)
            target._p.append(ins_el)
        else:
            comment_rows.append(row)

    buf = BytesIO()
    doc.save(buf)
    if comment_rows:
        return annotate_docx(buf.getvalue(), comment_rows, author=author, initials=initials)
    return buf.getvalue()
