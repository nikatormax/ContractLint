from contractlint.analyzer import analyze_contract


def test_flags_missing_sections():
    findings = analyze_contract("Настоящий документ содержит только общий текст.")
    assert len(findings) == 8
    assert any(x["Раздел"] == "Предмет договора" for x in findings)


def test_does_not_flag_present_sections_when_terms_are_described():
    text = """
    Предмет договора: поставка оборудования.
    Цена договора составляет 100 рублей.
    Оплата производится в течение 10 рабочих дней после получения счёта.
    Срок поставки до 31 декабря 2027 года.
    Ответственность сторон: пеня 0,1% за каждый день просрочки.
    Совокупная ответственность не может превышать суммы договора.
    Договор может быть расторгнут по соглашению сторон.
    Разрешение споров в суде.
    Реквизиты сторон: ИНН и банковские реквизиты.
    Приёмка оборудования оформляется актом.
    """
    assert analyze_contract(text) == []


def test_flags_missing_payment_deadline():
    findings = analyze_contract("Порядок оплаты: заказчик производит оплату после выставления счёта.")
    assert any(x["rule_id"] == "payment_deadline" for x in findings)


def test_flags_missing_acceptance_procedure():
    findings = analyze_contract("Предмет договора: оказание услуг по техническому обслуживанию.")
    assert any(x["rule_id"] == "acceptance_procedure" for x in findings)


def test_flags_liability_without_cap_and_penalty_formula():
    findings = analyze_contract("Ответственность сторон: за нарушение обязательств уплачивается неустойка.")
    ids = {x["rule_id"] for x in findings}
    assert "liability_cap" in ids
    assert "penalty_amount" in ids


def test_flags_one_sided_termination_right():
    text = "Заказчик вправе отказаться от исполнения договора. Порядок расторжения установлен настоящим разделом."
    findings = analyze_contract(text)
    assert any(x["rule_id"] == "termination_balance" for x in findings)
