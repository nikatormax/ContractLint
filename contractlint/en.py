SECTIONS = {
    "subject": "Scope and deliverables", "price": "Contract price",
    "payment": "Payment terms", "term": "Performance deadlines",
    "liability": "Liability", "termination": "Termination",
    "disputes": "Dispute resolution", "details": "Party details",
}

FINDINGS = {
    "placeholder": ("Unfilled field", "Check blanks and template variables before signing."),
    "identifier": ("Party or bank details", "Check the number length and tax or registration check digits."),
    "party_conflict": ("Inconsistent identifiers", "Compare the identifiers given for this party."),
    "invalid_date": ("Invalid calendar date", "Verify the day, month and year."),
    "date_order": ("Reversed date range", "The end date precedes the start date."),
    "amount_conflict": ("Amount mismatch", "The ruble amount in words differs from the numeric amount."),
    "extra_charge": ("Additional fees", "Check whether the fee applies and is included in the price."),
    "reference": ("Clause reference", "Check the target of this internal reference."),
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
    key = row.get("rule_id", "")
    if key in SECTIONS or key == "profile":
        title = PROFILES.get(row.get("Раздел", ""), row.get("Раздел", key)) if key == "profile" else SECTIONS[key]
        return title, "No matching wording found. Check the contract and its attachments."
    if key not in FINDINGS:
        return row.get("Раздел", key), row.get("Замечание", "")
    title, message = FINDINGS[key]
    if key == "payment_conflict":
        message += " Compare with «" + row["Замечание"].partition("«")[2]
    return title, message
