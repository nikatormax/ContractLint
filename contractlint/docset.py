"""Cross-check a set of related contract documents (contract, specs, addenda, UPD/invoices)."""
import re


def _classify_doc(name: str, text: str) -> str:
    head = (name + "\n" + "\n".join(text.splitlines()[:12])).lower()
    if re.search(r"\b(?:дополнительн\w+\s+соглашен\w*|допсоглашен\w*|дс\s*№)", head):
        return "addendum"
    if re.search(r"\b(?:упд|универсальн\w+\s+передаточн|торг-12|товарн\w+\s+накладн|сч[её]т\s+на\s+оплату|сч[её]т\s*№|акт\s+(?:сдачи|при[её]ма|оказанн))", head):
        return "closing"
    if re.search(r"\bспецификаци[яи]\b", head) and not re.search(r"договор\s+поставки\s*№", head):
        return "spec"
    return "contract"


def _extract_doc_info(name: str, text: str) -> dict:
    clean = re.sub(r"\s*\[(?:Непринятая правка|Комментарий) Word[^\]]*\]", "", text)
    kind = _classify_doc(name, clean)
    head = "\n".join(clean.splitlines()[:30])

    # Contract number reference
    if kind == "contract":
        num_m = re.search(r"договор[^\n№]{0,50}№\s*([А-ЯЁA-Z0-9./-]+)", head, re.IGNORECASE)
    else:
        num_m = re.search(r"к\s+договору[^\n№]{0,50}№\s*([А-ЯЁA-Z0-9./-]+)|по\s+договору[^\n№]{0,50}№\s*([А-ЯЁA-Z0-9./-]+)", clean, re.IGNORECASE)
    contract_num = ""
    contract_num_quote = ""
    if num_m:
        contract_num = (num_m.group(1) or (num_m.group(2) if num_m.lastindex and num_m.lastindex >= 2 else "") or "").strip()
        contract_num_quote = num_m.group(0).strip()

    inns = set(re.findall(r"\bИНН(?:\s*/\s*КПП)?\s*[:№-]?\s*(\d{10,12})\b", clean, re.IGNORECASE))
    accounts = set(
        m.replace(" ", "")
        for m in re.findall(r"\b(?:р\s*/\s*с|расч[её]тный\s+сч[её]т)\s*[:№-]?\s*№?\s*(\d[\d ]{18,30}\d)(?!\d)", clean, re.IGNORECASE)
        if len(m.replace(" ", "")) == 20
    )

    vat = ""
    if re.search(r"\bбез\s+ндс\b|ндс\s+не\s+облагается", clean, re.IGNORECASE):
        vat = "без НДС"
    else:
        vm = re.search(r"\bндс\s*[:—-]?\s*(\d{1,2})\s*%", clean, re.IGNORECASE)
        if vm:
            vat = f"{vm.group(1)}%"

    # Extract items & quantities: either from "Наименование | ... | Кол-во" table rows or "Наименование — 120 ед./шт."
    items = {}
    for line in clean.splitlines():
        if "|" in line:
            cells = [c.strip() for c in line.split("|") if c.strip()]
            if len(cells) >= 2 and not re.search(r"\b(?:наименование|итого|всего|ндс)\b", line, re.IGNORECASE):
                # Look for item name (first non-numeric cell) and quantity
                item_name = next((c for c in cells if not re.fullmatch(r"[\d.,\s]+", c)), "")
                qty_val = None
                # If 4+ cells [No, Name, Price, Qty, Sum] -> cells[-2]; if [Name, Qty] -> cells[1]
                candidates = [cells[-2]] if len(cells) >= 4 else cells[1:]
                for cand in candidates:
                    qm = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(?:шт\.?|ед\.?|компл\.?|кг|м|тонн\w*)?", cand, re.IGNORECASE)
                    if qm:
                        qty_val = float(qm.group(1).replace(",", "."))
                        break
                if item_name and qty_val is not None:
                    items[item_name.lower()] = (qty_val, line.strip())
        else:
            for m in re.finditer(r"([А-ЯЁA-Z][А-ЯЁа-яёA-Za-z0-9 «»\"-]{2,60}?)\s*[—:-]\s*(\d+(?:[.,]\d+)?)\s*(?:шт\.?|ед\.?|единиц\w*|компл\.?)\b", line):
                item_name = " ".join(m.group(1).split())
                if not re.search(r"\b(?:срок|оплат|гаранти|договор)\b", item_name, re.IGNORECASE):
                    items[item_name.lower()] = (float(m.group(2).replace(",", ".")), line.strip())

    # Total amount
    totals = []
    for m in re.finditer(r"(?:итого[^\n\d]{0,40}|общая\s+(?:цена|сумма|стоимость)[^\n\d]{0,60}|на\s+сумму\s+|всего\s+к\s+оплате[^\n\d]{0,30})(\d[\d\s\xa0]{0,18}(?:[.,]\d{1,2})?)\s*(?:руб|₽|\|)?", clean, re.IGNORECASE):
        raw_num = re.sub(r"[\s\xa0]", "", m.group(1)).replace(",", ".")
        try:
            val = float(raw_num)
            if val > 0:
                totals.append((val, m.group(0).strip()))
        except ValueError:
            pass

    return {
        "name": name,
        "kind": kind,
        "contract_num": contract_num,
        "contract_num_quote": contract_num_quote,
        "inns": inns,
        "accounts": accounts,
        "vat": vat,
        "items": items,
        "total": totals[-1] if totals else None,
    }


def check_document_set(docs: list[tuple[str, str]]) -> list[dict]:
    """Compare a set of related contract documents and return cross-document findings."""
    if len(docs) < 2:
        return []
    infos = [_extract_doc_info(name, text) for name, text in docs]
    base = next((d for d in infos if d["kind"] == "contract"), infos[0])
    specs = [d for d in infos if d["kind"] == "spec"]
    addenda = [d for d in infos if d["kind"] == "addendum"]
    closings = [d for d in infos if d["kind"] == "closing"]

    # Build effective state from base contract + specs + addenda
    effective_num = base["contract_num"]
    effective_inns = set(base["inns"])
    effective_accounts = set(base["accounts"])
    effective_vat = base["vat"]
    effective_items = dict(base["items"])
    effective_items_src = {k: (base["name"], v[1]) for k, v in base["items"].items()}

    for sp in specs:
        for k, v in sp["items"].items():
            effective_items[k] = v
            effective_items_src[k] = (sp["name"], v[1])
        if not effective_vat and sp["vat"]:
            effective_vat = sp["vat"]

    for ad in addenda:
        effective_accounts.update(ad["accounts"])
        if ad["vat"]:
            effective_vat = ad["vat"]
        for k, v in ad["items"].items():
            effective_items[k] = v
            effective_items_src[k] = (ad["name"], v[1])

    findings = []

    def add(rule_id: str, severity: str, title: str, issue: str, doc_a: str, quote_a: str, doc_b: str, quote_b: str):
        findings.append({
            "rule_id": rule_id,
            "severity": severity,
            "Раздел": title,
            "Замечание": issue,
            "Документ 1": doc_a,
            "Фрагмент 1": quote_a,
            "Документ 2": doc_b,
            "Фрагмент 2": quote_b,
        })

    for doc in infos:
        if doc is base:
            continue
        if effective_num and doc["contract_num"] and doc["contract_num"].lower() != effective_num.lower():
            add("set_contract_number", "Высокий", "Номер договора",
                f"В «{doc['name']}» указан номер договора «{doc['contract_num']}» вместо «{effective_num}».",
                base["name"], base["contract_num_quote"], doc["name"], doc["contract_num_quote"])

        if effective_inns and doc["inns"] and not doc["inns"].issubset(effective_inns):
            extra = ", ".join(sorted(doc["inns"] - effective_inns))
            add("set_inn", "Высокий", "ИНН стороны",
                f"В «{doc['name']}» обнаружен ИНН {extra}, отсутствующий в основном договоре.",
                base["name"], ", ".join(sorted(effective_inns)), doc["name"], ", ".join(sorted(doc["inns"])))

        if effective_accounts and doc["accounts"] and not doc["accounts"].issubset(effective_accounts) and doc["kind"] != "addendum":
            extra = ", ".join(sorted(doc["accounts"] - effective_accounts))
            add("set_account", "Высокий", "Расчётный счёт",
                f"В «{doc['name']}» указан р/с {extra}, не совпадающий с реквизитами договора.",
                base["name"], ", ".join(sorted(effective_accounts)), doc["name"], extra)

        if effective_vat and doc["vat"] and doc["vat"] != effective_vat and doc["kind"] != "addendum":
            add("set_vat", "Высокий", "Ставка НДС",
                f"Ставка НДС в «{doc['name']}» ({doc['vat']}) отличается от действующего условия ({effective_vat}).",
                base["name"], effective_vat, doc["name"], doc["vat"])

    # Compare effective item quantities against closing documents (UPD / Act / TORG-12)
    targets = closings if closings else [d for d in infos if d is not base and d["kind"] != "addendum"]
    for cl in targets:
        if effective_items and cl["items"]:
            for key, (cl_qty, cl_quote) in cl["items"].items():
                # Exact or substring item name match
                match_key = key if key in effective_items else next(
                    (ek for ek in effective_items if key in ek or ek in key), None
                )
                if match_key is not None:
                    eff_qty, _ = effective_items[match_key]
                    src_doc, src_quote = effective_items_src[match_key]
                    if src_doc == cl["name"]:
                        continue
                    diff = eff_qty - cl_qty
                    if abs(diff) > 1e-6:
                        add(
                            "set_quantity",
                            "Высокий",
                            "Количество товара / объём",
                            f"Расхождение количества по позиции «{key}»: в «{src_doc}» — {eff_qty:g}, в «{cl['name']}» — {cl_qty:g} (разница {abs(diff):g}). Проверьте частичную поставку или наличие допсоглашения.",
                            src_doc,
                            src_quote,
                            cl["name"],
                            cl_quote,
                        )

    return findings
