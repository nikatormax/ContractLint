"""Local consistency checks for explicitly labelled Russian contract data."""
import re
from datetime import date


def valid_id(label, value):
    if not value.isascii() or not value.isdigit() or not int(value):
        return False
    if label == "инн":
        def check(weights):
            return sum(int(n) * w for n, w in zip(value, weights)) % 11 % 10

        weights = [2, 4, 10, 3, 5, 9, 4, 6, 8]
        if len(value) == 10:
            return check(weights) == int(value[-1])
        return (len(value) == 12 and check([7] + weights) == int(value[-2])
                and check([3, 7] + weights) == int(value[-1]))
    if label in ("огрн", "огрнип"):
        size = 13 if label == "огрн" else 15
        return len(value) == size and int(value[:-1]) % (size - 2) % 10 == int(value[-1])
    return len(value) == (9 if label in ("бик", "кпп") else 20)


_BIK_WEIGHTS = (7, 1, 3) * 7 + (7, 1)


def valid_bank_account(label, account, bik):
    """Validate 20-digit Russian bank account against 9-digit BIK (CBR algorithm)."""
    if not (valid_id("бик", bik) and len(account) == 20 and account.isdigit()):
        return True
    is_corr = label.startswith("к") or "корреспондент" in label
    prefix = ("0" + bik[4:6]) if is_corr else bik[-3:]
    digits = [int(ch) for ch in (prefix + account)]
    return sum(d * w for d, w in zip(digits, _BIK_WEIGHTS)) % 10 == 0


INN_KPP = re.compile(r"\bинн\s*/\s*кпп\b\s*[:№-]?\s*(\d{1,20})\s*/\s*(\d{1,20})(?!\d)")
IDENTIFIER = re.compile(
    r"(?<!/)\b(инн|кпп|огрнип|огрн|бик|[рк]\s*/\s*с|(?:расч[её]тный|корреспондентский) сч[её]т)"
    r"\b(?!\s*/\s*кпп)\s*[:№-]?\s*№?\s*(\d+(?: \d+)*)(?!\d)")
DATE = re.compile(r"(?<![\d.])(\d{1,2})([./-])(\d{1,2})\2(\d{4})(?!\d)")
MONEY = re.compile(
    r"(?<![\d.,])(\d{1,15}(?: \d{3}){0,4})(?:[.,]\d{2})? *(?:руб(?:лей|ля|ль)?\.?|₽)?"
    r" *\(([а-яё ]{2,150})\) *(руб\w*|₽)?")
WORDS = {}
for start, step, words in [
    (0, 1, "ноль один два три четыре пять шесть семь восемь девять десять одиннадцать двенадцать тринадцать четырнадцать пятнадцать шестнадцать семнадцать восемнадцать девятнадцать"),
    (20, 10, "двадцать тридцать сорок пятьдесят шестьдесят семьдесят восемьдесят девяносто"),
    (100, 100, "сто двести триста четыреста пятьсот шестьсот семьсот восемьсот девятьсот"),
]:
    WORDS.update({word: start + i * step for i, word in enumerate(words.split())})
WORDS.update(одна=1, две=2)
SCALES = {word: n for n, forms in [
    (1000, "тысяча тысячи тысяч"), (10**6, "миллион миллиона миллионов"),
    (10**9, "миллиард миллиарда миллиардов")] for word in forms.split()}


def rubles(words):
    total = group = 0
    limit = 10**12
    for word in words.split():
        if word in SCALES and SCALES[word] < limit:
            limit = SCALES[word]
            total += (group or 1) * limit
            group = 0
        elif word in WORDS:
            group += WORDS[word]
        else:
            return None
    return total + group


TRACK_RE = re.compile(r"\[Непринятая правка Word(?::\s*([^\]]+))?\]", re.IGNORECASE)
COMMENT_RE = re.compile(r"\[Комментарий Word:\s*([^\]]+)\]", re.IGNORECASE)
_NUM_CELL_RE = re.compile(r"^(\d+(?:[\s\xa0]\d{3})*(?:[.,]\d{1,4})?|\d+(?:[.,]\d{1,4})?)\s*(?:руб(?:лей|ля|ль)?\.?|₽)?$", re.IGNORECASE)


def _cell_number(cell: str):
    cleaned = cell.strip()
    m = _NUM_CELL_RE.match(cleaned)
    if not m:
        return None
    raw = re.sub(r"[\s\xa0]", "", m.group(1)).replace(",", ".")
    try:
        return float(raw)
    except ValueError:
        return None


def _fmt_money(val: float) -> str:
    return f"{val:,.2f}".replace(",", " ").replace(".00", "")


def _check_table_math(rows, add):
    in_price_table = False
    line_totals = []
    subtotal_no_vat = None
    vat_amount = None

    for row in rows:
        raw = row[1]
        if "|" not in raw:
            in_price_table = False
            line_totals = []
            subtotal_no_vat = None
            vat_amount = None
            continue
        cells = [c.strip() for c in re.sub(r"\s*\[(?:Непринятая правка|Комментарий) Word[^\]]*\]", "", raw).split("|")]
        lower_line = row[2]
        if re.search(r"\b(?:наименование|товар|работ|услуг)\b", lower_line) and re.search(r"\b(?:стоимост|цен[аы]|сумм[аы])\b", lower_line):
            in_price_table = True
            line_totals = []
            subtotal_no_vat = None
            vat_amount = None
            continue
        if not in_price_table:
            continue

        nums = [_cell_number(c) for c in cells]
        valid_nums = [n for n in nums if n is not None]
        if not valid_nums:
            continue

        # Summary rows: Итого без НДС / НДС / Итого с НДС
        label_text = " ".join(c.lower() for c in cells[:-1] if _cell_number(c) is None)
        last_num = valid_nums[-1]
        if re.search(r"\b(?:итого|всего)\b", label_text) and "без ндс" in label_text:
            subtotal_no_vat = last_num
            if line_totals and abs(sum(line_totals) - subtotal_no_vat) > 0.05:
                add("table_math", "Арифметика таблицы", "Высокий",
                    f"Сумма строк ({_fmt_money(sum(line_totals))}) не равна «Итого без НДС» ({_fmt_money(subtotal_no_vat)}).",
                    "Пересчитайте строки спецификации и промежуточный итог.", row)
            continue

        if re.search(r"(?:^|\b)ндс\b", label_text) and not re.search(r"\b(?:итого|всего)\b", label_text):
            vat_amount = last_num
            rate_m = re.search(r"(\d{1,2})\s*%", label_text)
            if rate_m and subtotal_no_vat is not None:
                rate = float(rate_m.group(1)) / 100.0
                expected_vat = subtotal_no_vat * rate
                if abs(expected_vat - vat_amount) > 1.0:
                    add("table_math", "Арифметика таблицы", "Высокий",
                        f"НДС {rate_m.group(1)}% от {_fmt_money(subtotal_no_vat)} составляет {_fmt_money(expected_vat)}, а указано {_fmt_money(vat_amount)}.",
                        "Проверьте ставку и расчёт суммы НДС.", row)
            continue

        if re.search(r"\b(?:итого|всего)\b", label_text):
            if subtotal_no_vat is not None and vat_amount is not None:
                expected_grand = subtotal_no_vat + vat_amount
                if abs(expected_grand - last_num) > 0.05:
                    add("table_math", "Арифметика таблицы", "Высокий",
                        f"Итого с НДС ({_fmt_money(last_num)}) не совпадает с суммой без НДС и НДС ({_fmt_money(expected_grand)}).",
                        "Проверьте итоговую сумму к оплате в таблице.", row)
            elif line_totals and subtotal_no_vat is None and vat_amount is None:
                if abs(sum(line_totals) - last_num) > 0.05:
                    add("table_math", "Арифметика таблицы", "Высокий",
                        f"Сумма строк ({_fmt_money(sum(line_totals))}) не равна итоговой строке ({_fmt_money(last_num)}).",
                        "Проверьте расчёт итоговой суммы таблицы.", row)
            continue

        # Regular item row: [№, Наименование, Цена, Кол-во, Сумма] or [Наименование, Цена, Кол-во, Сумма]
        if len(cells) >= 3 and all(n is not None for n in nums[-3:]):
            a, b, total_cell = nums[-3], nums[-2], nums[-1]
            expected = a * b
            if abs(expected - total_cell) > 0.05:
                add("table_math", "Арифметика таблицы", "Высокий",
                    f"В строке таблицы {_fmt_money(a)} × {_fmt_money(b)} = {_fmt_money(expected)}, но указано {_fmt_money(total_cell)}.",
                    "Сверьте цену за единицу, количество и стоимость позиции.", row)
            line_totals.append(total_cell)


def check_rows(rows, add):
    parties = {}
    numbers = {r[0] for r in rows if r[0]}
    for row in rows:
        text = row[2]
        for target in re.findall(r"\b(?:пункт(?:ом|е|у|а)?|п\.)\s*(\d+(?:\.\d+)*)\s+(?:настоящего\s+)?договора\b", text):
            if target not in numbers:
                add("reference", "Ссылка на пункт", "Средний", f"Пункт {target} не найден.",
                    "Проверьте нумерацию и ссылку в оригинале.", row)
        for tc_match in TRACK_RE.finditer(row[1]):
            detail = (tc_match.group(1) or "").strip()
            msg = f"Непринятая правка Word ({detail})." if detail else "В пункте остались непринятые правки режима рецензирования Word."
            add("track_changes", "Непринятые правки", "Высокий", msg,
                "Примите или отклоните правки в документе перед подписанием.", row)
        for cm_match in COMMENT_RE.finditer(row[1]):
            add("word_comment", "Комментарий Word", "Средний",
                f"В документе остался комментарий ({cm_match.group(1).strip()}).",
                "Проверьте и удалите рабочие комментарии перед подписанием.", row)
        cleaned_blanks = re.sub(
            r"_{3,}\s*/\s*[а-яёa-z][^/_]{1,40}/?|(?:(?:генеральный\s+)?директор|руководитель|подпись)\s*:?\s*_{3,}",
            "",
            text,
        )
        if (re.search(r"\{\{[^}]+\}\}|\[(?:указать|вставить|фио|сумма|дата|адрес|срок|n)\b[^\]]*\]", text)
                or (re.search(r"_{3,}|«_{1,}»|№\s*_{2,}|\b20\d_\b", cleaned_blanks)
                    and not re.search(r"^\s*(?:м\.?\s*п\.?|подпись|должность|расшифровка)\s*$", cleaned_blanks))):
            add("placeholder", "Незаполненное поле", "Средний", "Найден шаблонный фрагмент.",
                "Заполните поле или проверьте, что место оставлено для подписи.", row)
        found_ids = []
        for match in INN_KPP.finditer(text):
            inn_val, kpp_val = match.groups()
            for lbl, val in (("инн", inn_val), ("кпп", kpp_val)):
                if not valid_id(lbl, val):
                    add("identifier", "Реквизиты", "Высокий", f"Проверьте {lbl.upper()} {val}.",
                        "Сверьте длину номера и исходные данные. Для ИНН и ОГРН проверяется контрольная цифра.", row)
                else:
                    found_ids.append((lbl, val, val))
            party = re.search(r"\b(заказчик|исполнитель|подрядчик|арендатор|арендодатель|поставщик|покупатель)\s*[:,—-]?\s*$", text[:match.start()])
            if party:
                previous = parties.setdefault((party[1], "инн"), inn_val)
                if previous != inn_val:
                    add("party_conflict", "Разные реквизиты", "Высокий",
                        f"{party[1].capitalize()} указан с разными ИНН — {previous} и {inn_val}.",
                        "Сверьте данные стороны во всех разделах.", row)
        for match in IDENTIFIER.finditer(text):
            label, raw_value = match.groups()
            value = raw_value.replace(" ", "")
            if not valid_id(label, value):
                add("identifier", "Реквизиты", "Высокий", f"Проверьте {label.upper()} {raw_value}.",
                    "Сверьте длину номера и исходные данные. Для ИНН и ОГРН проверяется контрольная цифра.", row)
            else:
                found_ids.append((label, value, raw_value))
            party = re.search(r"\b(заказчик|исполнитель|подрядчик|арендатор|арендодатель|поставщик|покупатель)\s*[:,—-]?\s*$", text[:match.start()])
            if party and label in ("инн", "огрн", "огрнип"):
                previous = parties.setdefault((party[1], label), value)
                if previous != value:
                    add("party_conflict", "Разные реквизиты", "Высокий",
                        f"{party[1].capitalize()} указан с разными {label.upper()} — {previous} и {value}.",
                        "Сверьте данные стороны во всех разделах.", row)
        biks = [val for lbl, val, _ in found_ids if lbl == "бик"]
        if len(biks) == 1:
            bik = biks[0]
            for lbl, val, raw_val in found_ids:
                if lbl != "бик" and len(val) == 20 and not valid_bank_account(lbl, val, bik):
                    add("identifier", "Реквизиты", "Высокий",
                        f"Контрольный ключ счёта {raw_val} не соответствует БИК {bik}.",
                        "Сверьте расчётный/корреспондентский счёт и БИК банка.", row)
        last = None
        for m in DATE.finditer(text):
            try:
                current = date(int(m[4]), int(m[3]), int(m[1]))
            except ValueError:
                add("invalid_date", "Некорректная дата", "Высокий", f"Даты {m[0]} нет в календаре.",
                    "Проверьте день, месяц и год.", row)
                last = None
                continue
            if last and re.fullmatch(r"\s*(?:по|до|[-–—])\s*", text[last[1]:m.start()]) and last[0] > current:
                add("date_order", "Порядок дат", "Высокий", "Конец периода раньше начала.",
                    "Сверьте обе границы периода.", row)
            last = current, m.end()
        for m in MONEY.finditer(text):
            if not re.search(r"руб|₽", m[0]):
                continue
            amount = rubles(re.sub(r" руб(?:ль|ля|лей)$", "", m[2].strip()))
            if amount is not None and amount != int(m[1].replace(" ", "")):
                add("amount_conflict", "Расхождение суммы", "Высокий",
                    f"Цифрами указано {m[1]} руб., прописью — {amount} руб.",
                    "Сверьте сумму с расчётом и исправьте обе записи.", row)
        if re.search(r"\b(?:комисси[яюи]|дополнительн\w* (?:плат[её]ж|расход|сбор)|плата за обслуживание)", text):
            add("extra_charge", "Дополнительные платежи", "Средний", "Упоминаются расходы сверх основной цены.",
                "Проверьте, взимается ли плата и включена ли она в итоговую сумму.", row)
    _check_table_math(rows, add)
