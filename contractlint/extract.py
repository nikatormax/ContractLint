from io import BytesIO
from pathlib import Path
import re
from docx import Document
from docx.table import Table
from pypdf import PdfReader


def _run_windows_ocr(image):
    import asyncio
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(windows_ocr(image))
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, windows_ocr(image)).result()


def read_scan(content, index):
    import pypdfium2 as pdfium
    import sys
    with pdfium.PdfDocument(content) as pdf:
        page = pdf[index]
        image = page.render(scale=min(3, 3500 / max(page.get_size()))).to_pil()
        if sys.platform == "win32":
            return _run_windows_ocr(image)
        import pytesseract
        return pytesseract.image_to_string(image, lang="rus", timeout=60)


TRACK_CHANGE_TAG = "[Непринятая правка Word]"


def _walk_paragraph_xml(node, in_del=False):
    out = []
    has_track_change = False
    for child in node:
        tag = child.tag
        if tag in (_W + "del", _W + "moveFrom"):
            has_track_change = True
            continue
        if tag in (_W + "ins", _W + "moveTo"):
            has_track_change = True
            text, _ = _walk_paragraph_xml(child, in_del)
            out.append(text)
        elif tag == _W + "t" and not in_del:
            out.append(child.text or "")
        elif tag == _W + "tab" and not in_del:
            out.append("\t")
        elif tag in (_W + "br", _W + "cr") and not in_del:
            out.append("\n")
        elif tag not in (_W + "pPr", _W + "rPr"):
            text, child_tc = _walk_paragraph_xml(child, in_del)
            out.append(text)
            has_track_change = has_track_change or child_tc
    return "".join(out), has_track_change


def _paragraph_text(paragraph) -> str:
    text, has_tc = _walk_paragraph_xml(paragraph._p)
    if has_tc and text.strip():
        return f"{text} {TRACK_CHANGE_TAG}"
    return text


def _extract_table(table):
    rows = []
    for row in table.rows:
        seen = set()
        cells = []
        nested = []
        for cell in row.cells:
            if cell._tc not in seen:
                seen.add(cell._tc)
                parts = [_paragraph_text(p).strip() for p in cell.paragraphs]
                cell_text = " ".join(t for t in parts if t)
                cells.append(" ".join(cell_text.split()))
                for subtable in cell.tables:
                    nested.extend(_extract_table(subtable))
        if any(cells):
            rows.append(" | ".join(cells))
        rows.extend(nested)
    return rows


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_ROMAN = [(1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"),
          (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]
_RUSSIAN = "абвгдежзиклмнопрстуфхцчшщэюя"


def _letters(value, alphabet):
    out = ""
    while value > 0:
        value, rem = divmod(value - 1, len(alphabet))
        out = alphabet[rem] + out
    return out


def _format_number(value, fmt):
    if fmt in ("lowerLetter", "upperLetter"):
        out = _letters(value, "abcdefghijklmnopqrstuvwxyz")
        return out.upper() if fmt == "upperLetter" else out
    if fmt in ("russianLower", "russianUpper"):
        out = _letters(value, _RUSSIAN)
        return out.upper() if fmt == "russianUpper" else out
    if fmt in ("lowerRoman", "upperRoman"):
        out = ""
        for size, digits in _ROMAN:
            while value >= size:
                out += digits
                value -= size
        return out.upper() if fmt == "upperRoman" else out
    return str(value)


class _Numbering:
    """Resolve list labels from numbering.xml so extracted text matches what Word shows."""

    def __init__(self, doc):
        try:
            self.root = doc.part.numbering_part.element
        except (KeyError, NotImplementedError, AttributeError):
            self.root = None
        self.counters = {}
        self._levels = {}

    @staticmethod
    def _child(parent, tag, attr, value):
        for node in parent.iterchildren(_W + tag):
            if node.get(_W + attr) == value:
                return node
        return None

    def level(self, num_id, ilvl):
        key = (num_id, ilvl)
        if key not in self._levels:
            self._levels[key] = self._lookup(num_id, ilvl)
        return self._levels[key]

    def _lookup(self, num_id, ilvl):
        if self.root is None:
            return None
        num = self._child(self.root, "num", "numId", str(num_id))
        if num is None or num.find(_W + "abstractNumId") is None:
            return None
        abstract = self._child(self.root, "abstractNum", "abstractNumId",
                               num.find(_W + "abstractNumId").get(_W + "val"))
        override = self._child(num, "lvlOverride", "ilvl", str(ilvl))
        lvl = override.find(_W + "lvl") if override is not None else None
        if lvl is None and abstract is not None:
            lvl = self._child(abstract, "lvl", "ilvl", str(ilvl))
        if lvl is None:
            return None

        def val(tag, default):
            node = lvl.find(_W + tag)
            return node.get(_W + "val", default) if node is not None else default

        start = int(val("start", "1"))
        if override is not None and override.find(_W + "startOverride") is not None:
            start = int(override.find(_W + "startOverride").get(_W + "val", start))
        return val("numFmt", "decimal"), val("lvlText", f"%{ilvl + 1}."), start

    def prefix(self, num_id, ilvl):
        info = self.level(num_id, ilvl)
        if info is None or info[0] in ("bullet", "none"):
            return ""
        state = self.counters.setdefault(num_id, {})
        state[ilvl] = state.get(ilvl, info[2] - 1) + 1
        for deeper in [k for k in state if k > ilvl]:
            del state[deeper]

        def render(match):
            level = int(match[1]) - 1
            level_info = self.level(num_id, level)
            if level_info is None:
                return ""
            return _format_number(state.get(level, level_info[2]), level_info[0])

        text = re.sub(r"%(\d)", render, info[1]).strip()
        return text + " " if text else ""


def _num_pr(paragraph):
    pPr = paragraph._p.pPr
    if pPr is not None and pPr.numPr is not None:
        return pPr.numPr
    style = paragraph.style
    while style is not None:
        style_pPr = style._element.pPr
        if style_pPr is not None and style_pPr.numPr is not None:
            return style_pPr.numPr
        style = style.base_style
    return None


def _paragraph_prefix(paragraph, numbering):
    numPr = _num_pr(paragraph)
    if numPr is None or numPr.numId is None or not numPr.numId.val:
        return ""
    ilvl = numPr.ilvl.val if numPr.ilvl is not None else 0
    return numbering.prefix(numPr.numId.val, ilvl)


def extract_text(filename: str, content: bytes, ocr=False, progress=None) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix == ".txt":
        encodings = ("utf-16",) if content.startswith((b"\xff\xfe", b"\xfe\xff")) else ("utf-8-sig", "cp1251", "koi8-r")
        for encoding in encodings:
            try:
                return content.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError("Не удалось определить кодировку TXT.")
    if suffix == ".docx":
        doc = Document(BytesIO(content))
        chunks = []
        numbering = _Numbering(doc)
        for item in doc.iter_inner_content():
            if isinstance(item, Table):
                chunks.extend(_extract_table(item))
            else:
                text = _paragraph_text(item)
                if text.strip():
                    prefix = _paragraph_prefix(item, numbering)
                    if prefix and not text.lstrip()[0].isdigit():
                        text = prefix + text.lstrip()
                chunks.append(text)
        return "\n".join(chunks)
    if suffix == ".pdf":
        pages = []
        reader = PdfReader(BytesIO(content))
        total = len(reader.pages)
        for index, page in enumerate(reader.pages):
            if progress:
                progress(index + 1, total)
            text = page.extract_text() or ""
            if not text.strip() and ocr:
                text = read_scan(content, index)
            pages.append(text if text.strip() else f"[Страница {index+1} без текста]")
        return "\n".join(pages)
    raise ValueError("Поддерживаются только PDF, DOCX и TXT.")


async def windows_ocr(image):
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

    engine = OcrEngine.try_create_from_language(Language("ru"))
    if not engine:
        raise ValueError("Установите русский компонент OCR в параметрах языка Windows.")
    buf = BytesIO()
    image.save(buf, format="PNG")
    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream)
    writer.write_bytes(buf.getvalue())
    await writer.store_async()
    stream.seek(0)
    decoder = await BitmapDecoder.create_async(stream)
    bitmap = await decoder.get_software_bitmap_async()
    result = await engine.recognize_async(bitmap)
    return "\n".join(line.text for line in result.lines)
