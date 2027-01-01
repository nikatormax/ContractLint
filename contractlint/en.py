SECTIONS = {
    "subject": "Scope and deliverables", "price": "Contract price",
    "payment": "Payment terms", "term": "Performance deadlines",
    "liability": "Liability", "termination": "Termination",
    "disputes": "Dispute resolution", "details": "Party details",
}

FINDINGS = {
    "payment_deadline": ("Payment deadline", "Specify when payment is due and what starts the clock."),
    "payment_conflict": ("Conflicting deadlines", "Check whether both deadlines refer to the same payment."),
    "acceptance_procedure": ("Acceptance", "Specify how and when the customer approves delivery."),
    "unlimited_liability": ("Potentially unlimited liability", "Review exposure and exceptions."),
    "liability_cap": ("Liability cap", "No explicit cap found. Check the limit and exclusions."),
    "penalty_amount": ("Penalty amount", "No rate or amount found. Check the calculation."),
    "termination_balance": ("Termination rights", "Only one party appears to have an express right to terminate. Check notice and settlement terms."),
}

PROFILES = {"Поставка": "Delivery terms", "Аренда": "Return of property",
            "Подряд": "Warranty and defects", "Услуги": "Proof of service"}


def summary(row):
    key = row["rule_id"]
    if key in SECTIONS or key == "profile":
        title = PROFILES[row["Раздел"]] if key == "profile" else SECTIONS[key]
        return title, "No matching wording found. Check the contract and its attachments."
    title, message = FINDINGS[key]
    if key == "payment_conflict":
        message += " Compare with «" + row["Замечание"].partition("«")[2]
    return title, message
