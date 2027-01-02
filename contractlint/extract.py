from io import BytesIO
from pathlib import Path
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


def _extract_table(table):
    rows = []
    for row in table.rows:
        seen = set()
        cells = []
        nested = []
        for cell in row.cells:
            if cell._tc not in seen:
                seen.add(cell._tc)
                cell_text = " ".join(p.text.strip() for p in cell.paragraphs if p.text.strip())
                cells.append(" ".join(cell_text.split()))
                for subtable in cell.tables:
                    nested.extend(_extract_table(subtable))
        if any(cells):
            rows.append(" | ".join(cells))
        rows.extend(nested)
    return rows


def _paragraph_prefix(paragraph, counters):
    pPr = paragraph._p.pPr
    numPr = pPr.numPr if pPr is not None else None
    if numPr is None and paragraph.style is not None:
        style_pPr = paragraph.style._element.pPr
        numPr = style_pPr.numPr if style_pPr is not None else None
    if numPr is None:
        return ""
    numId_el = numPr.numId
    ilvl_el = numPr.ilvl
    if numId_el is None:
        return ""
    num_id = numId_el.val
    ilvl = ilvl_el.val if ilvl_el is not None else 0
    state = counters.setdefault(num_id, [])
    while len(state) <= ilvl:
        state.append(0)
    state[ilvl] += 1
    del state[ilvl + 1:]
    return ".".join(str(n) for n in state) + ". "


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
        counters = {}
        for item in doc.iter_inner_content():
            if isinstance(item, Table):
                chunks.extend(_extract_table(item))
            else:
                text = item.text
                if text.strip():
                    prefix = _paragraph_prefix(item, counters)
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
