from io import BytesIO
from pathlib import Path
from docx import Document
from docx.table import Table
from pypdf import PdfReader


def read_scan(content, index):
    import pypdfium2 as pdfium
    import sys
    with pdfium.PdfDocument(content) as pdf:
        page = pdf[index]
        image = page.render(scale=min(3, 3500 / max(page.get_size()))).to_pil()
        if sys.platform == "win32":
            import asyncio
            return asyncio.run(windows_ocr(image))
        import pytesseract
        return pytesseract.image_to_string(image, lang="rus", timeout=60)


def extract_text(filename: str, content: bytes, ocr=False) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix == ".txt":
        for encoding in ("utf-8-sig", "cp1251"):
            try:
                return content.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError("Не удалось определить кодировку TXT.")
    if suffix == ".docx":
        chunks = []
        for item in Document(BytesIO(content)).iter_inner_content():
            if isinstance(item, Table):
                chunks.extend(" | ".join(cell.text for cell in row.cells) for row in item.rows)
            else:
                chunks.append(item.text)
        return "\n".join(chunks)
    if suffix == ".pdf":
        pages = []
        for index, page in enumerate(PdfReader(BytesIO(content)).pages):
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
