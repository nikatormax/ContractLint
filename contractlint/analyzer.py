import re
from typing import Dict, List

# These rules are heuristic. They identify text that deserves a human review;
# they do not determine legal validity or replace jurisdiction-specific advice.
RULES = [
    {
        "id": "subject",
        "title": "Предмет договора",
        "severity": "Высокий",
        "patterns": [r"\bпредмет договора\b", r"\bобязуется .* (?:поставить|выполнить|оказать|передать)\b"],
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
        "patterns": [r"\bпорядок оплаты\b", r"\bоплата производится\b", r"\bоплат[аыу]\b", r"\bпредоплат", r"\bаванс\b", r"\bрасч[её]т[ыа]"],
        "advice": "Проверьте сроки оплаты, основание платежа, комплект документов и условия окончательного расчёта.",
    },
    {
        "id": "term",
        "title": "Сроки исполнения",
        "severity": "Высокий",
        "patterns": [r"\bсрок выполнения\b", r"\bсрок поставки\b", r"\bсрок оказания\b", r"\bсрок исполнения\b", r"\bдо .* года\b"],
        "advice": "Проверьте начальный и конечный сроки, этапы, условия их переноса и последствия просрочки.",
    },
    {
        "id": "liability",
        "title": "Ответственность сторон",
        "severity": "Средний",
        "patterns": [r"\bнеустойк", r"\bпен[яи]\b", r"\bштраф", r"\bответственность сторон\b", r"\bответственност[ьи]\b"],
        "advice": "Проверьте основания ответственности, размер санкций, предел ответственности и исключения.",
    },
    {
        "id": "termination",
        "title": "Расторжение договора",
        "severity": "Средний",
        "patterns": [r"\bрасторг\w*", r"\bодносторонн.* отказ", r"\bпрекращени[ея] договора\b", r"\bотказаться от исполнения\b"],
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
    r"\bне позднее\b",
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
    r"\bподписан(?:ия|ии|ный|ного)\b",
]

CAP_PATTERNS = [
    r"\bпредел ответственности\b",
    r"\bсовокупн\w*\s+ответственност",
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
    r"\b\d+(?:[.,]\d+)?\s*%\b",
    r"\b\d+(?:[.,]\d+)?\s*процент",
    r"\bза каждый день\b",
    r"\bза каждый случай\b",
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

def analyze_contract(text: str) -> List[Dict[str, str]]:
    normalized = re.sub(r"\s+", " ", text.lower())
    findings: List[Dict[str, str]] = []
    present = {}

    for rule in RULES:
        present[rule["id"]] = _matches(rule["patterns"], normalized)
        if not present[rule["id"]]:
            findings.append(_finding(
                rule["id"],
                rule["title"],
                rule["severity"],
                f"Не обнаружены характерные формулировки раздела «{rule['title']}».",
                rule["advice"],
            ))

    # Payment timing: the existence of a payment clause does not mean its due date is clear.
    if present["payment"] and not _matches(PAYMENT_DEADLINE_PATTERNS, normalized):
        findings.append(_finding(
            "payment_deadline",
            "Срок оплаты",
            "Высокий",
            "Условия оплаты обнаружены, но конкретный срок или момент платежа не найден.",
            "Укажите срок оплаты и событие, с которого он исчисляется: счёт, акт, поставка или получение комплекта документов.",
        ))

    # Acceptance evidence is especially relevant for delivery, work and services.
    has_delivery_or_work = _matches(
        [r"\bпоставк", r"\bтовар", r"\bоборудован", r"\bработ", r"\bуслуг", r"\bподряд"],
        normalized,
    )
    if has_delivery_or_work and not _matches(ACCEPTANCE_PATTERNS, normalized):
        findings.append(_finding(
            "acceptance_procedure",
            "Порядок приёмки",
            "Средний",
            "Не найдено явное описание приёмки товара, работ или услуг.",
            "Проверьте, определены ли срок приёмки, состав документов, порядок проверки и срок направления мотивированных замечаний.",
        ))

    # A missing cap is a review prompt, not proof of unlimited liability.
    if present["liability"] and not _matches(CAP_PATTERNS, normalized):
        findings.append(_finding(
            "liability_cap",
            "Предел ответственности",
            "Средний",
            "Явное ограничение общего размера ответственности не обнаружено.",
            "Проверьте, установлен ли предел совокупной ответственности, какие санкции в него входят и какие исключения предусмотрены.",
        ))

    if present["liability"] and _matches(UNLIMITED_PATTERNS, normalized):
        findings.append(_finding(
            "unlimited_liability",
            "Неограниченная ответственность",
            "Высокий",
            "Обнаружена формулировка, которая может указывать на отсутствие ограничения ответственности.",
            "Проверьте объём такого обязательства, исключения, причинную связь, возмещаемые убытки и возможность согласовать предел ответственности.",
        ))

    if present["liability"] and _matches([r"\bнеустойк", r"\bпен[яи]\b", r"\bштраф"], normalized):
        if not _matches(PENALTY_PATTERNS, normalized):
            findings.append(_finding(
                "penalty_amount",
                "Размер неустойки",
                "Средний",
                "Упоминание штрафа или неустойки найдено, но конкретная ставка или формула расчёта не обнаружена.",
                "Проверьте размер санкции, базу расчёта, период начисления и общий предел.",
            ))

    # Flag only an explicit one-sided unilateral termination right.
    customer_right = _matches(
        [r"\bзаказчик\b.{0,100}\b(?:вправе|имеет право)\b.{0,100}\b(?:отказаться|расторгнуть)\b"],
        normalized,
    )
    contractor_right = _matches(
        [r"\b(?:исполнитель|подрядчик|поставщик)\b.{0,100}\b(?:вправе|имеет право)\b.{0,100}\b(?:отказаться|расторгнуть)\b"],
        normalized,
    )
    if present["termination"] and customer_right != contractor_right:
        findings.append(_finding(
            "termination_balance",
            "Баланс прав на отказ от договора",
            "Средний",
            "Найдено явно сформулированное право на односторонний отказ только одной стороны.",
            "Проверьте, является ли такое распределение прав намеренным и согласованы ли основания отказа, уведомление, расчёты и компенсация расходов.",
        ))

    return findings
