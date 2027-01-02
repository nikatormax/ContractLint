"""Local PII and sensitive entity anonymizer for Russian contracts."""
import re


_PATTERNS = [
    ("ОРГАНИЗАЦИЯ", re.compile(r"\b(?:ООО|АО|ПАО|ЗАО|ОАО|НКО)\s*[«\"„][^»\"”]{2,120}[»\"”]", re.I)),
    ("ИП", re.compile(r"\bИП\s+[А-ЯЁ][а-яё]+\s+[А-ЯЁ][а-яё]+(?:\s+[А-ЯЁ][а-яё]+)?")),
    ("ИНН_КПП", re.compile(r"\bИНН\s*/\s*КПП\s*[:№-]?\s*\d{10,12}\s*/\s*\d{9}\b", re.I)),
    ("ИНН", re.compile(r"\bИНН\s*[:№-]?\s*\d{10,12}\b", re.I)),
    ("КПП", re.compile(r"\bКПП\s*[:№-]?\s*\d{9}\b", re.I)),
    ("ОГРН", re.compile(r"\bОГРН(?:ИП)?\s*[:№-]?\s*\d{13,15}\b", re.I)),
    ("БИК", re.compile(r"\bБИК\s*[:№-]?\s*\d{9}\b", re.I)),
    ("СЧЁТ", re.compile(r"\b(?:[рк]\s*/\s*с|(?:расч[её]тный|корреспондентский)\s+сч[её]т)\s*[:№-]?\s*№?\s*\d{20}\b", re.I)),
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("ТЕЛЕФОН", re.compile(r"(?<!\d)(?:\+7|8)[\s()-]*\d{3}[\s()-]*\d{3}[\s()-]*\d{2}[\s()-]*\d{2}(?!\d)")),
    ("ПАСПОРТ", re.compile(r"\bпаспорт\s*(?:серия\s*)?\d{2}\s*\d{2}\s*(?:№|номер)?\s*\d{6}\b", re.I)),
    ("ФИО", re.compile(
        r"\b[А-ЯЁ][а-яё]{1,30}\s+[А-ЯЁ][а-яё]{1,30}\s+[А-ЯЁ][а-яё]{2,30}"
        r"(?:вича|вны|вичу|вне|вичем|вной|виче|ича|ичны|ичу|ичне|ичем|ичной|вич|вна|ич|на)\b"
        r"|(?!М\.\s*П\.)[А-ЯЁ]\.\s*[А-ЯЁ]\.\s*[А-ЯЁ][а-яё]{2,30}\b"
        r"|\b[А-ЯЁ][а-яё]{2,30}\s+(?!М\.\s*П\.)[А-ЯЁ]\.\s*[А-ЯЁ]\."
    )),
]


def anonymize(text: str):
    """Replace sensitive entities with deterministic session tokens; return (masked_text, mapping)."""
    mapping = {}
    reverse = {}
    counters = {}
    result = text

    for kind, pattern in _PATTERNS:
        def _replace(match, label=kind):
            original = match.group(0)
            key = " ".join(original.split())
            if key in reverse:
                return reverse[key]
            counters[label] = counters.get(label, 0) + 1
            token = f"[{label}_{counters[label]}]"
            reverse[key] = token
            mapping[token] = original
            return token

        result = pattern.sub(_replace, result)
    return result, mapping


def deanonymize(text: str, mapping: dict) -> str:
    """Restore original entities from session mapping."""
    result = text
    for token, original in mapping.items():
        result = result.replace(token, original)
    return result
