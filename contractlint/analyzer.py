import re

from typing import Dict, List

from contractlint.checks import check_rows
from contractlint.profiles import check_custom_profile

# These rules are heuristic. They identify text that deserves a human review;
# they do not determine legal validity or replace jurisdiction-specific advice.
RULES = [
    {
        "id": "subject",
        "title": "Предмет договора",
        "severity": "Высокий",
        "patterns": [r"\bпредмет договора\b", r"\bобязуется\s+(?:[^.!?]{1,80}\s+)?(?:поставить|выполнить|оказать|передать)\b"],
        "advice": "Проверьте, достаточно ли конкретно определены предмет, объём, характеристики и результат обязательств.",
    },
    {
        "id": "price",
        "title": "Цена договора",
        "severity": "Высокий",
        "patterns": [r"\bцена договора\b", r"\bстоимость работ\b", r"\bобщая сумма\b", r"\bцена составляет\b", r"\bстоимость услуг\b"],
        "advice": "Проверьте цену, валюту, НДС, включённые расходы и порядок изменения стоимости.",
    },
    {
        "id": "payment",
        "title": "Порядок оплаты",
        "severity": "Высокий",
        "patterns": [r"\bпорядок оплаты\b", r"\bоплата производится\b", r"\bоплат[аыу]\b", r"\bпредоплат", r"\bаванс\b", r"\bрасч[её]т[ыа]\b"],
        "advice": "Проверьте сроки оплаты, основание платежа, комплект документов и условия окончательного расчёта.",
    },
    {
        "id": "term",
        "title": "Сроки исполнения",
        "severity": "Высокий",
        "patterns": [r"\bсрок выполнения\b", r"\bсрок поставки\b", r"\bсрок оказания\b", r"\bсрок исполнения\b", r"\bдо [^.!?]{1,40} года\b"],
        "advice": "Проверьте начальный и конечный сроки, этапы, условия их переноса и последствия просрочки.",
    },
    {
        "id": "liability",
        "title": "Ответственность сторон",
        "severity": "Средний",
        "patterns": [r"\bнеустойк", r"\bпен[яи]\b", r"\bштраф", r"\bответственность сторон\b", r"(?<!ограниченной )(?<!дополнительной )\bответственност(?:ь|и|ью)\b"],
        "advice": "Проверьте основания ответственности, размер санкций, предел ответственности и исключения.",
    },
    {
        "id": "termination",
        "title": "Расторжение договора",
        "severity": "Средний",
        "patterns": [r"\bрасторг\w*", r"\bодносторонн[^.!?]{0,60} отказ", r"\bпрекращени[ея] договора\b", r"\bотказаться от исполнения\b"],
        "advice": "Проверьте основания, срок уведомления, порядок расчётов и последствия прекращения договора.",
    },
    {
        "id": "disputes",
        "title": "Разрешение споров",
        "severity": "Средний",
        "patterns": [r"\bарбитраж", r"\bподсудност", r"\bпретензионн", r"\bразрешение споров\b", r"\bсудебном порядке\b"],
        "advice": "Проверьте претензионный порядок, сроки ответа и компетентный суд.",
    },
    {
        "id": "details",
        "title": "Реквизиты сторон",
        "severity": "Низкий",
        "patterns": [r"\bреквизиты сторон\b", r"\bбанковские реквизиты\b", r"\bинн\b", r"\bбик\b", r"\bрасчётный счёт\b", r"\bрасчетный счет\b"],
        "advice": "Сверьте наименования, регистрационные и банковские реквизиты, адреса и полномочия подписантов.",
    },
]

PAYMENT_DEADLINE_PATTERNS = [
    r"\bв течение\s+\d+\s+(?:рабочих|банковских|календарных)?\s*дн",
    r"\bне позднее\s+\d",
    r"\bдо\s+\d{1,2}[./]\d{1,2}[./]\d{2,4}\b",
    r"\bежемесячно\b",
    r"\bв день\b",
    r"\bпо факту\b",
    r"\bв дату\b",
]

ACCEPTANCE_PATTERNS = [
    r"\bакт(?:а|у|ом|ы)?\b",
    r"\bпри[её]мк",
    r"\bнакладн",
    r"\bупд\b",
    r"\bпередаточн",
]

CAP_PATTERNS = [
    r"\bпредел ответственности\b",
    r"\bне может превышать\b",
    r"\bограничивается суммой\b",
    r"\bне более суммы договора\b",
    r"\bв пределах стоимости\b",
]

UNLIMITED_PATTERNS = [
    r"\bбез ограничения размера ответственности\b",
    r"\bне ограничивается размером\b",
    r"\bв полном объ[её]ме без ограничени",
]

PENALTY_PATTERNS = [
    r"\b\d+(?:[.,]\d+)?\s*%",
    r"\b\d+(?:[.,]\d+)?\s*процент",
]

PENALTY_EXEMPT_PATTERNS = [
    r"\b(?:ст\.?\s*395|ключев\w+\s+ставк\w+|ставк\w+\s+рефинансирован|1/\d+\s+ставк)",
    r"\b(?:сверх\s+неустойк|сверх\s+возмещения\s+убытков)",
    r"\bне\s+освобождает\b[^.!?]{0,160}\b(?:штраф|неустойк|пен)",
    r"\bуплата\s+(?:штрафа|неустойки|пени)\s+(?:не\s+освобождает|осуществляется)",
    r"\bзач[её]т\b[^.!?]{0,160}\b(?:неусто[её]к|штраф|пен)",
    r"\b(?:в\s+размере\s+сумм\b|сумм\w*\s+наложенн\w*\s+штраф\w*|налогов\w+\s+орган\w*|коап\s+рф)\b",
]

def _matches(patterns: List[str], text: str) -> bool:
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in patterns)

def _finding(rule_id: str, section: str, severity: str, issue: str, advice: str, excerpt: str = "") -> Dict[str, str]:
    return {
        "rule_id": rule_id,
        "Раздел": section,
        "severity": severity,
        "Уровень риска": severity,
        "Замечание": issue,
        "Рекомендация": advice,
        "Фрагмент": excerpt,
    }



PROFILES = {
    "Поставка": (r"\bпоставк", r"доставк|самовывоз|место поставки", "место и способ доставки"),
    "Аренда": (r"\bаренд", r"возврат|вернуть", "порядок возврата имущества"),
    "Подряд": (r"\bподряд", r"гаранти|недостатк", "гарантии и устранение недостатков"),
    "Услуги": (r"\bуслуг", r"отч[её]т|акт\b", "документ, подтверждающий оказание услуг"),
}
SIDES = ["Обе стороны", "Заказчик", "Исполнитель"]


def detect_type(text):
    for scope in (text[:200], text):
        for name, (pattern, _, _) in PROFILES.items():
            if re.search(pattern, scope, re.I):
                return name
    return "Общий"


ABBREVIATIONS = re.compile(
    r"(?:^|\s)(?:г|руб|коп|ст|ч|п|пп|др|пр|ул|д|кв|оф|стр|корп|лит|рис|табл|см|им|тыс|млн|млрд|т\.\s*[дп])\.$",
    re.IGNORECASE,
)
INITIAL_END = re.compile(r"(?:^|[\s/.])[А-ЯЁ]\.$")


def clauses(text):
    point = ""
    for line in text.splitlines():
        if " | " in line:
            part = line.strip()
            if part:
                yield point, part, " ".join(part.lower().split())
            continue
        raw_parts = [p.strip() for p in re.split(r"(?<=[!?;])\s+|(?<!\b[пП]\.)(?<=[^\d]\.)\s+(?=[А-ЯЁ0-9])", line) if p.strip()]
        parts = []
        for part in raw_parts:
            if parts and (ABBREVIATIONS.search(parts[-1]) or INITIAL_END.search(parts[-1])):
                parts[-1] = f"{parts[-1]} {part}"
            else:
                parts.append(part)
        for part in parts:
            number = re.match(r"^(?!\d{1,2}\.\d{1,2}\.\d{4}\b)(\d+(?:\.\d+)+|\d+(?=[.)]))[.)]?\s*", part)
            if number:
                point = number[1]
            yield point, part, " ".join(part.lower().split())


def analyze_contract(text, profile="Общий", side="Обе стороны", custom_profile=None):
    rows = list(clauses(text))
    findings = []

    def add(key, title, level, issue, advice, row=None, draft=""):
        item = _finding(key, title, level, issue, advice, row[1] if row else "")
        item.update({"Пункт": row[0] if row else "", "Вариант": draft})
        findings.append(item)

    sections = {}
    for rule in RULES:
        hits = [r for r in rows if _matches(rule["patterns"], r[2])]
        sections[rule["id"]] = hits
        if not hits:
            add(rule["id"], rule["title"], rule["severity"],
                "Не найдены характерные формулировки.", rule["advice"])

    payments = sections["payment"]
    if payments and not any(_matches(PAYMENT_DEADLINE_PATTERNS, r[2]) for r in payments):
        add("payment_deadline", "Срок оплаты", "Высокий", "Момент платежа не определён явно.",
            "Уточните срок и событие, от которого он исчисляется.", payments[0],
            "Заказчик оплачивает [сумму] в течение [N] рабочих дней после [события].")

    terms = {}
    for row in payments:
        match = re.search(r"в течение (\d+) (рабочих |календарных |банковских )?дн\w* (после [^.;(]+|с момента [^.;(]+)", row[2])
        if match:
            stage = "advance" if re.search(r"\b(?:аванс|предоплат)\w*", row[2]) else (
                "final" if re.search(r"\b(?:окончательн|оставш\w* част)\w*", row[2]) else "general"
            )
            key = (stage, match[2], match[3].strip().rstrip(".;"))
            days, first = terms.setdefault(key, (match[1], row))
            if days != match[1]:
                add("payment_conflict", "Разные сроки оплаты", "Высокий",
                    f"Для похожего события указаны разные сроки. Сравните с п. {first[0] or 'без номера'} «{first[1]}».",
                    "Проверьте, относятся ли сроки к одному платежу.", row)

    work = next((r for r in rows if re.search(r"\b(?:поставк|товар|оборудован|работ(?:а|ы|у|ам|е|ой|ах)?\b|услуг|подряд)", r[2])), None)
    if work and not any(_matches(ACCEPTANCE_PATTERNS, r[2]) for r in rows):
        add("acceptance_procedure", "Приёмка", "Средний", "Не найден порядок приёмки.",
            "Укажите способ и срок проверки результата.", work,
            "В течение [N] дней после [события] заказчик подписывает акт или направляет мотивированные замечания.")

    liability = sections["liability"]
    unlimited = next((r for r in liability if _matches(UNLIMITED_PATTERNS + [r"ответственность не ограничена"], r[2])), None)
    if unlimited:
        add("unlimited_liability", "Ответственность", "Высокий", "Возможна неограниченная ответственность.",
            "Проверьте исключения и объём обязательств.", unlimited)
    elif liability and not any(_matches(CAP_PATTERNS, r[2]) for r in liability):
        anchor = next((r for r in liability if "ответственность сторон" in r[2]), liability[0])
        add("liability_cap", "Предел ответственности", "Средний", "Не найден явный предел ответственности.",
            "Согласуйте предел и исключения.", anchor,
            "Совокупная ответственность [стороны] ограничивается суммой [сумма], кроме [исключения].")
    for row in liability:
        if re.search(r"\b(?:неустойк|пен[яи]\b|штраф)", row[2]) and not _matches(
                PENALTY_PATTERNS + PENALTY_EXEMPT_PATTERNS + [r"\d\s*(?:руб|₽)"], row[2]):
            add("penalty_amount", "Неустойка", "Средний", "Не найдена ставка или сумма.",
                "Уточните базу, размер и период начисления.", row)

    rights = {}
    for row in rows:
        for m in re.finditer(r"\b(заказчик|покупатель|арендатор|исполнитель|подрядчик|поставщик|арендодатель)\s+(?:вправе|имеет право)\s+(?:(?!\bне\b)[^.!?;]{0,60}?\s+)?(?:расторгнуть|отказаться от)\b", row[2]):
            rights[SIDES[1 if m[1] in ('заказчик','покупатель','арендатор') else 2]] = row
    if len(rights) == 1:
        holder, row = next(iter(rights.items()))
        add("termination_balance", "Расторжение", "Высокий" if side not in (holder, SIDES[0]) else "Средний",
            "Явное право на отказ найдено только у одной стороны.",
            "Сверьте права сторон, сроки уведомления и порядок расчётов.", row)

    _CUSTOMER_RE = r"\b(?:заказчик|покупатель|арендатор)\w*"
    _CONTRACTOR_RE = r"\b(?:исполнитель|подрядчик|поставщик|арендодатель)\w*"

    def _risk_for(advantaged_side: str) -> str:
        if side == SIDES[0]:
            return "Средний"
        return "Низкий" if side == advantaged_side else "Высокий"

    # 1. Penalty cap asymmetry between Customer and Contractor
    cust_caps, contr_caps = [], []
    for row in liability:
        cap_m = re.search(r"\b(?:не\s+более|не\s+свыше|не\s+может\s+превышать)\s+(\d+(?:[.,]\d+)?)\s*%", row[2])
        if not cap_m:
            continue
        cap_val = float(cap_m.group(1).replace(",", "."))
        payer_m = re.search(r"\b(заказчик|покупатель|арендатор|исполнитель|подрядчик|поставщик|арендодатель)\s+(?:уплачивает|выплачивает|оплачивает|обязан\s+(?:уплатить|оплатить))", row[2])
        if payer_m:
            if payer_m.group(1) in ("заказчик", "покупатель", "арендатор"):
                cust_caps.append((cap_val, row))
            else:
                contr_caps.append((cap_val, row))
    if cust_caps and contr_caps:
        min_cust = min(c[0] for c in cust_caps)
        max_cust = max(c[0] for c in cust_caps)
        min_contr = min(c[0] for c in contr_caps)
        max_contr = max(c[0] for c in contr_caps)
        if max_contr > max_cust * 1.5:
            row_ref = max(contr_caps, key=lambda x: x[0])[1]
            add("penalty_asymmetry", "Асимметрия неустойки", _risk_for(SIDES[1]),
                f"Предел неустойки исполнителя/поставщика ({max_contr:g}%) выше предела заказчика/покупателя ({max_cust:g}%).",
                "Уравняйте верхние пределы неустойки сторон.", row_ref)
        elif max_cust > max_contr * 1.5 or min_contr < min_cust * 0.5:
            row_ref = max(cust_caps, key=lambda x: x[0])[1]
            add("penalty_asymmetry", "Асимметрия неустойки", _risk_for(SIDES[2]),
                f"Предел неустойки сторон несимметричен: у покупателя/заказчика до {max_cust:g}%, у поставщика/исполнителя от {min_contr:g}% до {max_contr:g}%.",
                "Проверьте баланс пределов неустойки по обязательствам сторон.", row_ref)

    # 2. Unilateral set-off / withholding from payment
    setoff_holders = {}
    for row in rows:
        if re.search(r"\b(?:произвести\s+зач[её]т|удержать\s+из|удерживать\s+из)\b[^!?]{0,180}\b(?:оплат|стоимост|вознагражден|причитающ)", row[2]):
            has_c = bool(re.search(_CUSTOMER_RE, row[2]))
            has_p = bool(re.search(_CONTRACTOR_RE, row[2]))
            c_subj = bool(re.search(_CUSTOMER_RE + r"[^!?]{0,100}\b(?:вправе|имеет\s+право)\b[^!?]{0,60}\b(?:произвести\s+зач[её]т|зач[её]т|удерж)", row[2]))
            p_subj = bool(re.search(_CONTRACTOR_RE + r"[^!?]{0,100}\b(?:вправе|имеет\s+право)\b[^!?]{0,60}\b(?:произвести\s+зач[её]т|зач[её]т|удерж)", row[2]))
            if c_subj or (has_c and not has_p):
                setoff_holders[SIDES[1]] = row
            elif p_subj or (has_p and not has_c):
                setoff_holders[SIDES[2]] = row
    if len(setoff_holders) == 1:
        holder, row = next(iter(setoff_holders.items()))
        add("unilateral_setoff", "Односторонний зачёт", _risk_for(holder),
            f"Право удерживать убытки/неустойку из оплаты закреплено за стороной «{holder}».",
            "Проверьте условие о бесспорном удержании и необходимость предварительного согласования.", row)

    # 3. One-sided exit fee (плата за односторонний отказ, ст. 310 ГК РФ)
    fee_payers = {}
    for row in rows:
        if re.search(r"\bплат[ауы]\s+за\s+(?:односторонний\s+)?отказ\b", row[2]):
            if re.search(_CONTRACTOR_RE + r"\s+обязуется\s+выплатить", row[2]):
                fee_payers[SIDES[2]] = row
            elif re.search(_CUSTOMER_RE + r"\s+обязуется\s+выплатить", row[2]):
                fee_payers[SIDES[1]] = row
    if len(fee_payers) == 1:
        payer, row = next(iter(fee_payers.items()))
        advantaged = SIDES[1] if payer == SIDES[2] else SIDES[2]
        add("termination_fee_asymmetry", "Плата за отказ", _risk_for(advantaged),
            f"Плата за немотивированный односторонний отказ установлена только для стороны «{payer}».",
            "Проверьте зеркальность платы за отказ от договора для обеих сторон.", row)

    # 4. Unilateral tax indemnity (налоговая оговорка ст. 406.1 ГК РФ)
    tax_rows = [r for r in rows if re.search(r"\b(?:406\.1|отказа\s+в\s+применении\s+налоговых\s+вычетов|доначисленных\s+с\s+сумм)\b", r[2])]
    if tax_rows:
        add("tax_indemnity", "Налоговая оговорка", _risk_for(SIDES[1]),
            "Включена оговорка о возмещении налоговых потерь (ст. 406.1 ГК РФ).",
            "Проверьте основания возмещения, обязанность обжалования актов ФНС и предел выплат.", tax_rows[0])

    if profile == "Авто":
        profile = detect_type(text)
    if profile in PROFILES:
        _, pattern, topic = PROFILES[profile]
        if not re.search(pattern, text, re.I):
            add("profile", profile, "Средний", f"Не удалось определить {topic}.",
                f"Проверьте {topic} в договоре и приложениях.")
    check_rows(rows, add)
    if custom_profile:
        check_custom_profile(text, rows, custom_profile, add)
    return findings
