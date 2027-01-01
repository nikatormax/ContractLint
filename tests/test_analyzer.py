from contractlint.analyzer import analyze_contract

def test_flags_missing_sections():
    findings = analyze_contract("Настоящий документ содержит только общий текст.")
    assert len(findings) == 8
    assert any(x["Раздел"] == "Предмет договора" for x in findings)

def test_does_not_flag_present_sections():
    text = """
    Предмет договора: поставка оборудования.
    Цена договора составляет 100 рублей.
    Оплата производится в течение 10 дней.
    Срок поставки до 31 декабря 2027 года.
    Ответственность сторон: пеня.
    Договор может быть расторгнут.
    Разрешение споров в суде.
    Реквизиты сторон: ИНН и банковские реквизиты.
    """
    assert analyze_contract(text) == []
