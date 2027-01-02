"""Customizable corporate contract review profiles (JSON)."""
import json
import re


DEFAULT_PROFILE = {
    "name": "Стандарт компании",
    "max_advance_pct": 30,
    "max_payment_days": 30,
    "min_warranty_months": 12,
    "max_penalty_pct": 0.1,
    "forbid_auto_renewal": True,
    "required_terms": [],
    "forbidden_phrases": [],
}


def load_profile(raw: str) -> dict:
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Профиль должен быть JSON-объектом.")
    merged = dict(DEFAULT_PROFILE)
    merged.update(data)
    if not isinstance(merged["name"], str):
        raise ValueError("Поле «name» должно быть строкой.")
    for key in ("max_advance_pct", "max_payment_days", "min_warranty_months", "max_penalty_pct"):
        value = merged[key]
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
            raise ValueError(f"Поле «{key}» должно быть числом или null.")
    for key in ("required_terms", "forbidden_phrases"):
        value = merged[key]
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError(f"Поле «{key}» должно быть списком строк.")
    if not isinstance(merged["forbid_auto_renewal"], bool):
        raise ValueError("Поле «forbid_auto_renewal» должно быть true или false.")
    return merged


def dump_profile(profile: dict) -> str:
    return json.dumps(profile, ensure_ascii=False, indent=2)


def check_custom_profile(text: str, rows, profile: dict, add):
    if not profile:
        return
    lower = text.lower()
    max_advance = profile.get("max_advance_pct")
    if max_advance is not None:
        for row in rows:
            if re.search(r"\b(?:аванс|предоплат)\w*", row[2]):
                for m in re.finditer(r"(\d+(?:[.,]\d+)?)\s*%", row[2]):
                    pct = float(m[1].replace(",", "."))
                    if pct > float(max_advance):
                        add("custom_advance", "Корпоративный профиль", "Высокий",
                            f"Аванс {pct:g}% превышает лимит профиля ({max_advance}%).",
                            "Согласуйте снижение аванса или исключение с руководством.", row)

    max_days = profile.get("max_payment_days")
    if max_days is not None:
        pay_kw = re.compile(r"\b(?:оплат\w*|плат[её]ж\w*|отсрочк\w*|расч[её]т\w*)\b")
        other_kw = re.compile(r"(?<!после\s)(?<!момента\s)\b(?:поставк|доставк|выполнен|оказан|устранен|гаранти)\w*")
        for row in rows:
            if pay_kw.search(row[2]):
                for m in re.finditer(r"\b(\d{1,4})\s+(?:рабочих|банковских|календарных)?\s*дн", row[2]):
                    window = row[2][max(0, m.start() - 60):m.start()]
                    pay_hits = list(pay_kw.finditer(window))
                    other_hits = list(other_kw.finditer(window))
                    if other_hits and (not pay_hits or other_hits[-1].start() > pay_hits[-1].start()):
                        continue
                    days = int(m[1])
                    if days > int(max_days):
                        add("custom_payment_days", "Корпоративный профиль", "Средний",
                            f"Срок оплаты {days} дн. превышает лимит профиля ({max_days} дн.).",
                            "Проверьте допустимость отсрочки по стандарту компании.", row)

    min_warranty = profile.get("min_warranty_months")
    if min_warranty is not None:
        for row in rows:
            if re.search(r"\bгаранти", row[2]):
                for m in re.finditer(r"\b(\d{1,3})\s+(месяц\w*|год\w*|лет)\b", row[2]):
                    months = int(m[1]) * (12 if m[2].startswith(("год", "лет")) else 1)
                    if months < int(min_warranty):
                        add("custom_warranty", "Корпоративный профиль", "Средний",
                            f"Гарантийный срок ({months} мес.) меньше стандарта профиля ({min_warranty} мес.).",
                            "Запросите увеличение гарантийного срока.", row)

    max_penalty = profile.get("max_penalty_pct")
    if max_penalty is not None:
        daily_re = re.compile(r"\b(?:за\s+каждый\s+день|в\s+день|ежедневн\w*|пен[яи])\b")
        onetime_fine_re = re.compile(r"\b(?:единовременн\w*|разов\w*)?\s*штраф\w*\b")
        cap_re = re.compile(r"\b(?:не\s+более|не\s+свыше|не\s+может\s+превышать|предел\w*|максимальн\w*)\b")
        for row in rows:
            if re.search(r"\b(?:неустойк|пен[яи]|штраф)", row[2]):
                if onetime_fine_re.search(row[2]) and not daily_re.search(row[2]) and not re.search(r"\bнеустойк", row[2]):
                    continue
                for m in re.finditer(r"(\d+(?:[.,]\d+)?)\s*%", row[2]):
                    before = row[2][max(0, m.start() - 35):m.start()]
                    if cap_re.search(before):
                        continue
                    rate = float(m[1].replace(",", "."))
                    if rate > float(max_penalty):
                        add("custom_penalty", "Корпоративный профиль", "Высокий",
                            f"Ставка неустойки {rate:g}% превышает лимит профиля ({max_penalty}%).",
                            "Снизьте ставку неустойки или добавьте предел ответственности.", row)

    if profile.get("forbid_auto_renewal"):
        for row in rows:
            if re.search(r"\b(?:автоматическ\w*\s+продл\w*|пролонгац\w*|считается продл[её]нным)\b", row[2]):
                add("custom_renewal", "Корпоративный профиль", "Средний",
                    "Обнаружена автопролонгация, запрещённая профилем компании.",
                    "Замените на продление по дополнительному соглашению.", row)

    for term in profile.get("required_terms", []):
        if term and term.lower() not in lower:
            add("custom_required", "Корпоративный профиль", "Средний",
                f"Не найдено обязательное условие профиля: «{term}».",
                "Добавьте условие или проверьте приложения к договору.")

    for phrase in profile.get("forbidden_phrases", []):
        if phrase:
            hit = next((r for r in rows if phrase.lower() in r[2]), None)
            if hit:
                add("custom_forbidden", "Корпоративный профиль", "Высокий",
                    f"Обнаружена запрещённая профилем формулировка: «{phrase}».",
                    "Исключите или переформулируйте условие.", hit)
