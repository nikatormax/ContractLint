"""Batch contract review across multiple files with XLSX risk registry export."""
from collections import Counter

from .analyzer import analyze_contract, detect_type
from .extract import extract_text
from .passport import extract_passport, write_simple_xlsx


def review_batch(
    files: list[tuple[str, bytes]],
    ocr: bool = False,
    profile: str = "Авто",
    side: str = "Обе стороны",
    custom_profile: dict | None = None,
) -> tuple[list[dict], bytes]:
    """Review multiple contracts and return (registry_rows, xlsx_bytes)."""
    registry = []
    for name, raw in files:
        try:
            text = extract_text(name, raw, ocr=ocr)
            kind = detect_type(text) if profile == "Авто" else profile
            findings = analyze_contract(text, kind, side, custom_profile)
            counts = Counter(f["severity"] for f in findings)
            card = {item["Поле"]: item["Значение"] for item in extract_passport(text)}
            top_risks = "; ".join(
                dict.fromkeys(f["Раздел"] for f in findings if f["severity"] == "Высокий")
            ) or "—"
            registry.append({
                "Файл": name,
                "Тип": kind,
                "Стороны": card.get("Стороны", "—"),
                "Цена / лимит": card.get("Цена / лимит", "—"),
                "Всего": len(findings),
                "Высокий": counts["Высокий"],
                "Средний": counts["Средний"],
                "Низкий": counts["Низкий"],
                "Ключевые риски": top_risks,
            })
        except Exception as exc:
            registry.append({
                "Файл": name,
                "Тип": "Ошибка",
                "Стороны": "—",
                "Цена / лимит": "—",
                "Всего": 0,
                "Высокий": 0,
                "Средний": 0,
                "Низкий": 0,
                "Ключевые риски": str(exc),
            })

    headers = ["Файл", "Тип", "Стороны", "Цена / лимит", "Всего", "Высокий", "Средний", "Низкий", "Ключевые риски"]
    grid = [headers] + [[row[h] for h in headers] for row in registry]
    return registry, write_simple_xlsx("BatchReview", grid)
