SECTIONS = {
    "subject": "Scope and deliverables", "price": "Contract price",
    "payment": "Payment terms", "term": "Performance deadlines",
    "liability": "Liability", "termination": "Termination",
    "disputes": "Dispute resolution", "details": "Party details",
}

FINDINGS = {
    "placeholder": ("Unfilled field", "Check blanks and template variables before signing."),
    "track_changes": ("Unaccepted Word edits", "This passage contains unaccepted Track Changes in Word. Accept or reject edits before signing."),
    "word_comment": ("Word comment", "A reviewer comment remains in the DOCX file. Review and remove working comments before signing."),
    "table_math": ("Table arithmetic mismatch", "A line item product, subtotal, VAT, or grand total in the price table does not add up."),
    "penalty_asymmetry": ("Asymmetric penalty caps", "Penalty caps differ substantially between the parties. Check balance of liability."),
    "unilateral_setoff": ("Unilateral set-off", "One party can withhold damages or penalties directly from payments due."),
    "termination_fee_asymmetry": ("One-sided termination fee", "An exit fee for unilateral termination applies to only one party."),
    "tax_indemnity": ("Tax indemnity clause", "The contract includes a tax loss indemnity clause (Art. 406.1 Civil Code)."),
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
    "custom_advance": ("Company profile: advance", "The advance exceeds the company profile limit."),
    "custom_payment_days": ("Company profile: payment term", "The payment term exceeds the company profile limit."),
    "custom_warranty": ("Company profile: warranty", "The warranty is shorter than the company profile requires."),
    "custom_penalty": ("Company profile: penalty", "The penalty rate exceeds the company profile limit."),
    "custom_renewal": ("Company profile: auto-renewal", "Automatic renewal is prohibited by the company profile."),
    "custom_required": ("Company profile: required term", "A term required by the company profile was not found:"),
    "custom_forbidden": ("Company profile: prohibited wording", "Wording prohibited by the company profile was found:"),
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
    if key in ("custom_required", "custom_forbidden"):
        message += " «" + row["Замечание"].partition("«")[2].rstrip(".")
    return title, message
