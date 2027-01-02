"""Contract passport extraction, penalty calculator, and passport exports."""
from io import BytesIO
import json
import re
from xml.sax.saxutils import escape as xml_escape
import zipfile

from docx import Document

from .analyzer import clauses, detect_type


def _first_match(rows, pattern, flags=re.IGNORECASE):
    rx = re.compile(pattern, flags)
    for pt, raw, low in rows:
        m = rx.search(raw)
        if m:
            return m, pt, raw
    return None, "", ""


def extract_passport(text: str) -> list[dict]:
    """Extract key contract attributes with clause numbers and source quotes."""
    clean_text = re.sub(r"\s*\[(?:Непринятая правка|Комментарий) Word[^\]]*\]", "", text)
    rows = list(clauses(clean_text))
    head = "\n".join(clean_text.splitlines()[:25])
    card = []

    def add(field: str, value: str, point: str = "", quote: str = ""):
        if value:
            card.append({
                "Поле": field,
                "Значение": " ".join(value.split()),
                "Пункт": point,
                "Источник": " ".join(quote.split())[:220],
            })

    add("Тип договора", detect_type(clean_text))

    num_m = re.search(r"договор[^\n№]{0,50}№\s*([А-ЯЁA-Z0-9./-]+)", head, re.IGNORECASE)
    if num_m:
        add("Номер договора", num_m.group(1), "", num_m.group(0))

    date_m = re.search(
        r"(?:«?\d{1,2}»?\s+(?:января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)\s+\d{4}\s*(?:г\.?|года)?|\b\d{1,2}[./]\d{1,2}[./]\d{4}\b)",
        head,
        re.IGNORECASE,
    )
    if date_m:
        add("Дата договора", date_m.group(0).strip(), "", date_m.group(0))

    orgs = []
    for m in re.finditer(r"\b(?:ООО|АО|ПАО|ЗАО|ОАО|НКО)\s*[«\"„][^»\"”]{2,100}[»\"”]|\bИП\s+[А-ЯЁ][а-яё]+\s+[А-ЯЁ][а-яё]+(?:\s+[А-ЯЁ][а-яё]+)?", clean_text):
        val = " ".join(m.group(0).split())
        if val not in orgs:
            orgs.append(val)
    if orgs:
        add("Стороны", " / ".join(orgs[:4]), "", head[:200])

    inns = []
    for m in re.finditer(r"\bИНН(?:\s*/\s*КПП)?\s*[:№-]?\s*(\d{10,12}(?:\s*/\s*\d{9})?)", clean_text, re.IGNORECASE):
        v = m.group(1).replace(" ", "")
        if v not in inns:
            inns.append(v)
    if inns:
        add("ИНН / КПП", ", ".join(inns[:4]))

    signers = []
    for m in re.finditer(r"в\s+лице\s+([^,]{5,90}?)(?:,\s*действующ|\s+действующ)", head, re.IGNORECASE):
        val = " ".join(m.group(1).split())
        if val not in signers:
            signers.append(val)
    if signers:
        add("Подписанты", "; ".join(signers[:2]), "", head[:220])

    # Price / total amount
    for pt, raw, low in rows:
        if re.search(r"\b(?:цена\s+договора|общая\s+цена|общая\s+сумма|стоимость\s+(?:товара|работ|услуг)\s+составляет)\b", low):
            money_m = re.search(r"\d[\d\s\xa0]{0,20}(?:[.,]\d{1,2})?\s*(?:\([^)]{3,140}\)\s*)?(?:руб(?:лей|ля|ль)?\.?|₽)", raw, re.IGNORECASE)
            if money_m:
                add("Цена / лимит", money_m.group(0), pt, raw)
                break

    vat_m, vat_pt, vat_q = _first_match(rows, r"(?:включая\s+НДС\s*\d{1,2}\s*%|в\s+том\s+числе\s+НДС\s*\d{1,2}\s*%|НДС\s+\d{1,2}\s*%|без\s+НДС|НДС\s+не\s+облагается)")
    if vat_m:
        add("НДС", vat_m.group(0), vat_pt, vat_q)

    adv_m, adv_pt, adv_q = _first_match(rows, r"(?:авансов\w+\s+плат[её]ж\s+не\s+предусмотрен|(?:аванс|предоплат)\w*[^.!?;]{0,60}?\d+(?:[.,]\d+)?\s*%)")
    if adv_m:
        add("Аванс", adv_m.group(0), adv_pt, adv_q)

    for pt, raw, low in rows:
        if re.search(r"\b(?:оплачивает|оплата\s+производится)\b", low):
            dm = re.search(r"(?:в\s+течение|не\s+позднее)\s+\d{1,4}(?:\s*\([^)]{1,40}\))?\s+(?:рабочих|банковских|календарных)?\s*дн\w*", raw, re.IGNORECASE)
            if dm:
                add("Срок оплаты", dm.group(0), pt, raw)
                break

    for pt, raw, low in rows:
        if re.search(r"\b(?:поставка\s+осуществляется|срок\s+(?:поставки|выполнения|оказания))\b", low):
            dm = re.search(r"(?:в\s+течение\s+[\d–-]{1,8}(?:\s*\([^)]{1,50}\))?\s+(?:рабочих|календарных)?\s*дн\w*|до\s+\d{1,2}[./]\d{1,2}[./]\d{4}|\bдо\s+\d{1,2}\s+[а-яё]+\s+\d{4}\s*г)", raw, re.IGNORECASE)
            if dm:
                add("Срок исполнения / поставки", dm.group(0), pt, raw)
                break

    war_m, war_pt, war_q = _first_match(rows, r"гарантийн\w+\s+срок[^.!?;]{0,120}?(?:не\s+менее\s+)?\d{1,3}(?:\s*\([^)]{1,30}\))?\s+(?:месяц\w*|год\w*|лет)")
    if war_m:
        m2 = re.search(r"(?:не\s+менее\s+)?\d{1,3}(?:\s*\([^)]{1,30}\))?\s+(?:месяц\w*|год\w*|лет)", war_m.group(0), re.IGNORECASE)
        add("Гарантийный срок", m2.group(0) if m2 else war_m.group(0), war_pt, war_q)

    pen_m, pen_pt, pen_q = _first_match(rows, r"(?:неустойк|пен[яи])\w*[^.!?;]{0,80}?\d+(?:[.,]\d+)?\s*%[^,.;!?]{0,95}")
    if pen_m:
        add("Неустойка", pen_m.group(0).strip(" ,.;"), pen_pt, pen_q)

    ren_m, ren_pt, ren_q = _first_match(rows, r"(?:автоматически\s+пролонгируется|автоматическ\w+\s+продл\w+|считается\s+продл[её]нным)")
    add("Автопролонгация", "Да (" + ren_m.group(0) + ")" if ren_m else "Не обнаружена", ren_pt, ren_q)

    disp_m, disp_pt, disp_q = _first_match(rows, r"арбитражн\w+\s+суд[а-яё\s.]{0,50}")
    if disp_m:
        court = re.split(r"\s+в\s+порядке\b|\s+в\s+соответствии\b", disp_m.group(0), maxsplit=1, flags=re.IGNORECASE)[0]
        add("Подсудность", court.strip(" ,.;"), disp_pt, disp_q)

    annexes = []
    for m in re.finditer(r"Приложение\s*№\s*(\d+(?:\.\d+)*)", clean_text, re.IGNORECASE):
        if m.group(1) not in annexes:
            annexes.append(m.group(1))
    if annexes:
        add("Приложения", ", ".join("№ " + a for a in annexes))

    return card


def calculate_penalty(
    amount: float,
    daily_rate_pct: float,
    days: int,
    cap_pct: float | None = None,
    grace_days: int = 0,
) -> dict:
    """Calculate contractual penalty with optional grace period and percentage cap."""
    if amount < 0 or daily_rate_pct < 0 or days < 0 or grace_days < 0:
        raise ValueError("Параметры расчёта неустойки не могут быть отрицательными.")
    billable_days = max(0, int(days) - int(grace_days))
    raw = round(float(amount) * (float(daily_rate_pct) / 100.0) * billable_days, 2)
    cap_amount = round(float(amount) * (float(cap_pct) / 100.0), 2) if cap_pct is not None and cap_pct > 0 else None
    capped = cap_amount is not None and raw > cap_amount
    payable = min(raw, cap_amount) if cap_amount is not None else raw

    def fmt(n: float) -> str:
        return f"{n:,.2f}".replace(",", " ").replace(".00", "")

    days_expr = f"({days} − {grace_days}) дн." if grace_days else f"{billable_days} дн."
    formula = f"{fmt(amount)} ₽ × {daily_rate_pct:g}% × {days_expr} = {fmt(raw)} ₽"
    if capped and cap_amount is not None:
        formula += f" → ограничено пределом {cap_pct:g}% ({fmt(cap_amount)} ₽)"
    return {
        "amount": float(amount),
        "daily_rate_pct": float(daily_rate_pct),
        "days": int(days),
        "grace_days": int(grace_days),
        "billable_days": billable_days,
        "raw_penalty": raw,
        "cap_amount": cap_amount,
        "capped": capped,
        "payable_penalty": payable,
        "formula": formula,
    }


def _col_name(idx: int) -> str:
    name = ""
    idx += 1
    while idx:
        idx, rem = divmod(idx - 1, 26)
        name = chr(65 + rem) + name
    return name


def write_simple_xlsx(sheet_name: str, rows: list[list]) -> bytes:
    """Write a minimal dependency-free OOXML .xlsx workbook."""
    row_xml = []
    for r_idx, row in enumerate(rows, 1):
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
        f'<sheets><sheet name="{xml_escape(sheet_name[:31])}" sheetId="1" r:id="rId1"/></sheets></workbook>'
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


def export_passport(card: list[dict], title: str, fmt: str) -> bytes:
    fmt = fmt.lower()
    if fmt == "json":
        return json.dumps({"title": title, "passport": card}, ensure_ascii=False, indent=2).encode("utf-8")
    if fmt == "xlsx":
        grid = [["Документ", title, "", ""], ["Поле", "Значение", "Пункт", "Источник"]]
        for item in card:
            grid.append([item["Поле"], item["Значение"], item["Пункт"], item["Источник"]])
        return write_simple_xlsx("Passport", grid)
    if fmt == "docx":
        doc = Document()
        doc.add_heading(f"Паспорт договора · {title}", level=1)
        table = doc.add_table(rows=1, cols=4)
        table.style = "Table Grid"
        for cell, col in zip(table.rows[0].cells, ("Поле", "Значение", "Пункт", "Источник")):
            cell.text = col
        for item in card:
            cells = table.add_row().cells
            cells[0].text = item["Поле"]
            cells[1].text = item["Значение"]
            cells[2].text = item["Пункт"]
            cells[3].text = item["Источник"]
        buf = BytesIO()
        doc.save(buf)
        return buf.getvalue()
    raise ValueError(f"Неподдерживаемый формат паспорта: {fmt}")
