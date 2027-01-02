from pathlib import Path
import hashlib
import re
from html import escape

import streamlit as st

from contractlint import __version__
from contractlint.analyzer import PROFILES, SIDES, analyze_contract, detect_type
from contractlint.anonymize import anonymize, deanonymize
from contractlint.batch import review_batch
from contractlint.compare import compare_blocks, highlight, protocol, protocol_pdf, protocol_xlsx, summarize_terms
from contractlint.docset import check_document_set
from contractlint.en import summary
from contractlint.extract import extract_text
from contractlint.local import suggest
from contractlint.passport import calculate_penalty, export_passport, extract_passport
from contractlint.profiles import DEFAULT_PROFILE, dump_profile, load_profile
from contractlint.report import report
from contractlint.word_comments import annotate_docx, export_track_changes_docx

st.set_page_config(page_title="ContractLint", page_icon="📄", layout="wide")
st.markdown("""<style>
.block-container{max-width:1480px;padding-top:4rem}
mark{background:#ffe7a3;color:#352c18;border-radius:4px}
.source{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.85}
[data-testid="stMetric"]{border:1px solid #82969555;padding:12px 20px;border-radius:14px}
[data-testid="stMetric"]{border-top:4px solid #148377}
[data-testid="stColumn"]:nth-child(2) [data-testid="stMetric"]{border-top-color:#c44141}
[data-testid="stColumn"]:nth-child(3) [data-testid="stMetric"]{border-top-color:#d79029}
[data-testid="stColumn"]:nth-child(4) [data-testid="stMetric"]{border-top-color:#6495bc}
.revision{padding:16px;border-radius:10px;overflow-wrap:anywhere;line-height:1.6}
.old{background:#cf525219;border-left:3px solid #ca5858}
.new{background:#18886b19;border-left:3px solid #18886b}
.new mark{background:#b4ebcf}
.old mark{background:#ffcac6}
</style>""", unsafe_allow_html=True)

with st.sidebar:
    st.title("ContractLint")
    english = st.selectbox("Язык / Language", ["Русский", "English"]) == "English"

    def tr(ru, en):
        return en if english else ru

    labels = dict(zip(
        ["Авто", "Общий", *PROFILES, *SIDES, "Все", "Высокий", "Средний", "Низкий", "Всего замечаний"],
        ["Auto", "General", "Supply", "Lease", "Works", "Services", "Both parties",
         "Customer", "Contractor", "All", "High", "Medium", "Low", "Total findings"],
    ))

    def label_for(value):
        return tr(value, labels[value])

    st.caption(tr(f"{__version__}  /  Локальная проверка", f"{__version__}  /  Local review"))
    st.divider()
    profile = st.selectbox(tr("Тип договора", "Contract type"), ["Авто", "Общий", *PROFILES], key="profile", format_func=label_for)
    side = st.radio(tr("Чьи интересы учитывать", "Review perspective"), SIDES, key="side", format_func=label_for)
    st.caption(tr("Выбор стороны влияет на оценку асимметрии неустойки, зачёта, налоговой оговорки и отказа.", "Perspective adjusts risk severity for unilateral clauses and asymmetric liability."))
    profile_file = st.file_uploader(
        tr("Профиль компании (JSON)", "Company profile (JSON)"),
        type=["json"],
        key="company_profile",
        help=tr("Лимиты аванса, отсрочки, гарантии и неустойки. Пример — examples/company-profile.json.",
                "Limits for advance, payment term, warranty and penalty. See examples/company-profile.json."),
    )
    company_profile = None
    if profile_file:
        try:
            company_profile = load_profile(profile_file.getvalue().decode("utf-8-sig"))
            st.caption(tr("Активен профиль: ", "Active profile: ") + (company_profile.get("name") or "—"))
        except Exception as exc:
            st.error(tr("Не удалось загрузить профиль. ", "Could not load profile. ") + str(exc))

    edit_profile = st.toggle(tr("Конструктор профиля", "Profile builder"))
    if edit_profile:
        base_p = dict(company_profile or DEFAULT_PROFILE)
        p_name = st.text_input(tr("Название профиля", "Profile name"), value=base_p["name"])
        p_adv = st.number_input(tr("Макс. аванс (%)", "Max advance (%)"), 0.0, 100.0, float(base_p["max_advance_pct"] or 30))
        p_days = st.number_input(tr("Макс. отсрочка (дн.)", "Max payment (days)"), 0, 3650, int(base_p["max_payment_days"] or 30))
        p_war = st.number_input(tr("Мин. гарантия (мес.)", "Min warranty (months)"), 0, 600, int(base_p["min_warranty_months"] or 12))
        p_pen = st.number_input(tr("Макс. пеня (%/день)", "Max penalty (%/day)"), 0.0, 100.0, float(base_p["max_penalty_pct"] or 0.1), step=0.05, format="%.3f")
        p_ren = st.toggle(tr("Запретить автопролонгацию", "Forbid auto-renewal"), value=bool(base_p["forbid_auto_renewal"]))
        p_req = st.text_input(tr("Обязательные условия (,)", "Required terms (,)"), value=", ".join(base_p["required_terms"]))
        p_forb = st.text_input(tr("Запрещённые фразы (,)", "Forbidden phrases (,)"), value=", ".join(base_p["forbidden_phrases"]))
        company_profile = load_profile(dump_profile({
            "name": p_name,
            "max_advance_pct": p_adv,
            "max_payment_days": p_days,
            "min_warranty_months": p_war,
            "max_penalty_pct": p_pen,
            "forbid_auto_renewal": p_ren,
            "required_terms": [x.strip() for x in p_req.split(",") if x.strip()],
            "forbidden_phrases": [x.strip() for x in p_forb.split(",") if x.strip()],
        }))
        st.download_button(tr("Скачать JSON профиля", "Download profile JSON"), dump_profile(company_profile), "company-profile.json")

    ocr = st.checkbox(
        tr("Распознавать сканы PDF", "Read scanned PDFs"),
        key="ocr",
        help=tr("Windows OCR или Tesseract с русским языком на Linux и macOS.", "Use Windows OCR or Tesseract with Russian data on Linux and macOS."),
    )
    use_ai = st.toggle(tr("Локальная модель Ollama", "Use local Ollama"))
    if use_ai:
        model = st.text_input(tr("Имя локальной модели", "Local model name"))
        mask_ai = st.checkbox(tr("Обезличивать перед отправкой", "Anonymize before sending"), value=True)
        st.caption(tr("По кнопке выбранное замечание с цитатой отправится на 127.0.0.1:11434. Используйте локальную модель.", "Requesting a draft sends the finding and quote to 127.0.0.1:11434. Use an offline model."))
    st.divider()
    st.caption(tr("Проверка по текстовым правилам. Результаты требуют ручной проверки и не являются юридическим заключением.", "Rule-based review of Russian contracts. Verify findings manually. This is not legal advice."))

st.title(tr("Проверка договора", "Contract review"))
uploaded = st.file_uploader(tr("Загрузите файл с компьютера", "Upload a Russian-language contract"), type=["pdf", "docx", "txt"], key="upload")
if uploaded:
    name, data = uploaded.name, uploaded.getvalue()
elif st.checkbox(tr("Открыть пример договора", "Try a sample contract"), key="demo"):
    name = tr("Пример.txt", "Sample.txt")
    data = (Path(__file__).parent / "examples/services.txt").read_bytes()
else:
    st.session_state.pop("document", None)
    st.session_state.pop("second", None)
    st.info(tr("Загрузите договор или откройте пример, чтобы увидеть замечания и скачать отчёт.", "Upload a contract or try the sample to review findings and download a report."))
    st.stop()

key = (name, hashlib.sha256(data).digest(), ocr)
if st.session_state.get("document", (None,))[0] != key:
    st.session_state.pop("document", None)
    st.session_state.pop("second", None)
    try:
        with st.spinner(tr("Читаем документ…", "Reading document…")):
            st.session_state.document = (key, extract_text(name, data, ocr))
    except Exception as exc:
        st.error(tr("Не удалось прочитать документ.", "Could not read the file.") + " " + str(exc))
        st.stop()
text = st.session_state.document[1]
if not re.sub(r"\[Страница \d+ без текста\]", "", text).strip():
    st.error(tr("Текст не найден. Для PDF попробуйте включить распознавание сканов.", "No text found. Try enabling OCR for scanned PDFs."))
    st.stop()
if re.search(r"\[Страница \d+ без текста\]", text):
    st.warning(tr("Часть страниц не распознана. Проверьте пропуски в тексте.", "Some pages could not be read. Check for gaps in the text."))
kind = detect_type(text) if profile == "Авто" else profile
rows = analyze_contract(text, kind, side, company_profile)
st.caption(f"{name}   ·   {label_for(kind)}   ·   {len(text):,} {tr('символов', 'characters')}")
levels = ["Высокий", "Средний", "Низкий"]
for col, label in zip(st.columns(4), ["Всего замечаний", *levels]):
    col.metric(label_for(label), len(rows) if label not in levels else sum(x["severity"] == label for x in rows))

review, passport_tab, revisions, multi_tab, source, export = st.tabs([
    tr("Замечания", "Findings"),
    tr("Паспорт и неустойка", "Passport & penalty"),
    tr("Сравнение редакций", "Compare versions"),
    tr("Комплект / Пакет", "Doc set / Batch"),
    tr("Текст договора", "Contract text"),
    tr("Скачать отчёт", "Download report"),
])


def show_source():
    st.caption(tr("Выделены цитаты из замечаний. У пропущенных условий цитат нет.", "Highlighted passages are quoted in the findings. Missing clauses have no quotes."))
    spans = set()
    for row in rows:
        quote = row["Фрагмент"]
        if quote:
            start = text.find(quote)
            if start >= 0:
                spans.add((start, start + len(quote)))
    chunks, pos = [], 0
    for start, end in sorted(spans):
        if start >= pos:
            chunks.extend([escape(text[pos:start]), "<mark>" + escape(text[start:end]) + "</mark>"])
            pos = end
    st.html('<div class="source">' + "".join(chunks) + escape(text[pos:]) + "</div>")


with source:
    show_source()

with review:
    document, panel_col = st.columns([1, 1], gap="large")
    with document, st.container(height=590):
        st.subheader(tr("Исходный текст", "Source text"))
        show_source()
    with panel_col, st.container(height=590):
        if not rows:
            st.success(tr("По выбранным правилам замечаний нет. Проверьте документ вручную.", "No findings under these rules. Review the document manually."))
        else:
            fcol1, fcol2 = st.columns([1, 1])
            level = fcol1.selectbox(tr("Уровень риска", "Risk level"), ["Все", *levels], format_func=label_for)
            query = fcol2.text_input(tr("Поиск по замечаниям", "Search findings")).strip().lower()
            filtered = [
                x for x in rows
                if level in ("Все", x["severity"])
                and (not query or query in (x["Раздел"] + " " + x["Замечание"] + " " + x["Фрагмент"]).lower())
            ]
            if not filtered:
                st.caption(tr("Нет замечаний по выбранному фильтру.", "No findings under this filter."))
            filtered.sort(key=lambda item: levels.index(item["severity"]))
            for row in filtered:
                with st.container(border=True):
                    title, explanation = summary(row) if english else (row["Раздел"], row["Замечание"])
                    st.subheader(title)
                    st.caption(label_for(row["severity"]) + tr(" риск", " risk") + (tr("  ·  п. ", "  ·  § ") + row["Пункт"] if row["Пункт"] else ""))
                    st.text(explanation)
                    if row["Фрагмент"]:
                        st.code(row["Фрагмент"], language=None, wrap_lines=True)
                    if not english:
                        st.write(row["Рекомендация"])
                    if row["Вариант"]:
                        st.info(tr("Возможная редакция · ", "Suggested wording · ") + row["Вариант"])
                    if use_ai:
                        draft_id = hashlib.sha1(f"{row['rule_id']}|{row['Пункт']}|{row['Фрагмент']}".encode()).hexdigest()[:10]
                        drafts = st.session_state.setdefault("drafts", {})
                        if st.button(tr("Предложить редакцию в Ollama", "Draft with Ollama"), key=f"draft_{draft_id}", disabled=not model.strip()):
                            try:
                                payload_row = dict(row)
                                mapping = {}
                                if mask_ai and payload_row.get("Фрагмент"):
                                    payload_row["Фрагмент"], mapping = anonymize(payload_row["Фрагмент"])
                                reply = suggest(model.strip(), payload_row)
                                drafts[draft_id] = deanonymize(reply, mapping) if mapping else reply
                            except Exception as exc:
                                st.error(tr("Проверьте запуск Ollama и имя модели.", "Check Ollama and the model name.") + " " + str(exc))
                        if draft_id in drafts:
                            st.text(drafts[draft_id])


@st.cache_data(show_spinner=False)
def _cached_passport_export(card, title, fmt):
    return export_passport(card, title, fmt)


with passport_tab:
    card = extract_passport(text)
    st.subheader(tr("Паспорт договора", "Contract passport"))
    st.dataframe(card, hide_index=True, use_container_width=True)
    p1, p2, p3 = st.columns(3)
    p1.download_button("Паспорт · XLSX", _cached_passport_export(card, name, "xlsx"), "ContractLint-passport.xlsx", type="primary")
    p2.download_button("Паспорт · DOCX", _cached_passport_export(card, name, "docx"), "ContractLint-passport.docx")
    p3.download_button("Паспорт · JSON", _cached_passport_export(card, name, "json"), "ContractLint-passport.json")
    st.divider()
    st.subheader(tr("Калькулятор неустойки", "Penalty calculator"))
    c1, c2, c3, c4, c5 = st.columns(5)
    c_amt = c1.number_input(tr("База начисления, ₽", "Base amount, ₽"), min_value=0.0, value=1_000_000.0, step=10_000.0)
    c_rate = c2.number_input(tr("Ставка, %/день", "Daily rate, %"), min_value=0.0, value=0.1, step=0.05, format="%.3f")
    c_days = c3.number_input(tr("Дней просрочки", "Overdue days"), min_value=0, value=30, step=1)
    c_grace = c4.number_input(tr("Льготный период, дн.", "Grace days"), min_value=0, value=0, step=1)
    c_cap = c5.number_input(tr("Предел, % (0 = нет)", "Cap, % (0 = none)"), min_value=0.0, value=10.0, step=1.0)
    calc_res = calculate_penalty(c_amt, c_rate, int(c_days), c_cap if c_cap > 0 else None, int(c_grace))
    st.info(calc_res["formula"])


with multi_tab:
    st.caption(tr(
        "Загрузите связанные документы (спецификацию, допсоглашение, УПД/счёт) для сверки с открытым договором или несколько договоров для пакетного реестра рисков.",
        "Upload related documents (specification, addendum, UPD/invoice) to cross-check against the active contract, or multiple contracts for a batch risk registry.",
    ))
    extra_files = st.file_uploader(
        tr("Дополнительные файлы", "Additional files"),
        type=["pdf", "docx", "txt"],
        accept_multiple_files=True,
        key="multi_files",
    )
    if extra_files:
        mode = st.radio(
            tr("Режим", "Mode"),
            [tr("Сверка комплекта с текущим договором", "Cross-check set with current contract"),
             tr("Пакетный реестр рисков (все файлы → XLSX)", "Batch risk registry (all files → XLSX)")],
            horizontal=True,
        )
        if "комплект" in mode.lower() or "set" in mode.lower():
            docs = [(name, text)] + [(f.name, extract_text(f.name, f.getvalue(), ocr)) for f in extra_files]
            issues = check_document_set(docs)
            if not issues:
                st.success(tr("Расхождений между документами комплекта не обнаружено.", "No cross-document discrepancies found."))
            else:
                st.dataframe(issues, hide_index=True, use_container_width=True)
        else:
            batch_input = [(name, data)] + [(f.name, f.getvalue()) for f in extra_files]
            reg, xlsx_bytes = review_batch(batch_input, ocr=ocr, profile=profile, side=side, custom_profile=company_profile)
            st.dataframe(reg, hide_index=True, use_container_width=True)
            st.download_button(tr("Скачать реестр рисков · XLSX", "Download risk registry · XLSX"),
                               xlsx_bytes, "ContractLint-registry.xlsx", type="primary")


@st.cache_data(show_spinner=False)
def _cached_report(rows, title, fmt):
    return report(rows, title, fmt)


@st.cache_data(show_spinner=False)
def _cached_annotated_docx(raw_docx, rows):
    return annotate_docx(raw_docx, rows)


@st.cache_data(show_spinner=False)
def _cached_track_changes_docx(raw_docx, rows):
    return export_track_changes_docx(raw_docx, rows)


@st.cache_data(show_spinner=False)
def _cached_protocol(changes, before, after, fmt):
    if fmt == "docx":
        return protocol(changes, before, after)
    if fmt == "pdf":
        return protocol_pdf(changes, before, after)
    return protocol_xlsx(changes, before, after)


with export:
    if rows:
        st.caption(tr("В отчёт входят все замечания независимо от фильтра.", "Reports include all findings in Russian, regardless of filters."))
        fmt = st.radio(tr("Формат", "Format"), ["DOCX", "PDF", "CSV"], horizontal=True).lower()
        try:
            st.download_button(tr("Скачать отчёт", "Download report"), _cached_report(rows, f"{name} · {kind} · {side}", fmt),
                               f"ContractLint.{fmt}", type="primary")
        except Exception as exc:
            st.error(tr("Ошибка экспорта.", "Export failed.") + " " + str(exc))
        if uploaded and name.lower().endswith(".docx"):
            dcol1, dcol2 = st.columns(2)
            dcol1.download_button(tr("Скачать DOCX с комментариями", "Download DOCX with comments"),
                                  _cached_annotated_docx(data, rows), "ContractLint-comments.docx")
            dcol2.download_button(tr("Скачать DOCX с правками (Track Changes)", "Download DOCX with Track Changes"),
                                  _cached_track_changes_docx(data, rows), "ContractLint-track-changes.docx")
    else:
        st.caption(tr("Нет замечаний для экспорта.", "No findings to export."))


def compare_versions():
    st.caption(tr("Слева исходный файл, справа новая редакция. Проверьте сопоставление пунктов и строк таблиц.",
                  "Original on the left, revision on the right. Verify clause and table row matches."))
    revision = st.file_uploader(tr("Новая редакция", "Revised document"), type=["txt", "docx", "pdf"], key="revision")
    if revision:
        filename, content = revision.name, revision.getvalue()
    elif not uploaded and st.checkbox(tr("Сравнить с изменённым примером", "Compare with sample revision"), key="pair"):
        filename = "services-v2.txt"
        content = (Path(__file__).parent / "examples" / filename).read_bytes()
    else:
        st.session_state.pop("second", None)
        return
    token = (filename, hashlib.sha256(content).digest(), ocr)
    if st.session_state.get("second", (None,))[0] != token:
        try:
            st.session_state.second = (token, extract_text(filename, content, ocr))
        except Exception as exc:
            st.error(tr("Ошибка чтения. ", "Read error. ") + str(exc))
            return
    other = st.session_state.second[1]
    if not other.strip() or re.search(r"\[Страница \d+ без текста\]", text + other):
        st.error(tr("Не все страницы прочитаны. Проверьте файлы и OCR.", "Incomplete text. Check both files and OCR."))
        return
    changes = compare_blocks(text, other)
    if not changes:
        st.success(tr("Различий в извлечённом тексте нет.", "Extracted text matches."))
        return
    added = sum(not item.old for item in changes)
    removed = sum(not item.new for item in changes)
    edited = len(changes) - added - removed
    st.write(tr(f"Изменено {edited}  ·  Добавлено {added}  ·  Удалено {removed}",
                f"Edited {edited}  ·  Added {added}  ·  Removed {removed}"))
    term_rows = summarize_terms(changes, side, english)
    if term_rows:
        st.dataframe(term_rows, column_config={
            0: tr("Условие", "Term"), 1: tr("Было", "Before"),
            2: tr("Стало", "After"), 3: tr("Влияние", "Impact"),
        }, hide_index=True)
    col_d, col_p, col_x = st.columns(3)
    col_d.download_button(tr("Протокол · DOCX", "Comparison · DOCX"),
                          _cached_protocol(changes, name, filename, "docx"), "ContractLint-diff.docx", type="primary")
    col_p.download_button(tr("Протокол · PDF", "Comparison · PDF"),
                          _cached_protocol(changes, name, filename, "pdf"), "ContractLint-diff.pdf")
    col_x.download_button(tr("Протокол · XLSX", "Comparison · XLSX"),
                          _cached_protocol(changes, name, filename, "xlsx"), "ContractLint-diff.xlsx")
    left, right = st.columns(2)
    left.text(name)
    right.text(filename)
    for item in changes:
        old, new = item.old, item.new
        if item.label(english):
            st.caption(item.label(english))
        a, b = highlight(old, new)
        left, right = st.columns(2)
        left.html(f'<div class="revision old">{a or "—"}</div>')
        right.html(f'<div class="revision new">{b or "—"}</div>')


with revisions:
    compare_versions()
