import hashlib
import re
from html import escape

import streamlit as st

from contractlint.analyzer import PROFILES, SIDES, analyze_contract, detect_type
from contractlint.extract import extract_text
from contractlint.local import suggest
from contractlint.report import report
from contractlint.en import summary

st.set_page_config(page_title="ContractLint", page_icon="📄", layout="wide")
st.markdown("""<style>
.block-container{max-width:1230px;padding-top:3rem}
mark{background:#ffe7a3;color:#352c18;border-radius:4px}
.source{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.85}
[data-testid="stMetric"]{border:1px solid #82969555;padding:12px 20px;border-radius:14px}
</style>""", unsafe_allow_html=True)
with st.sidebar:
    st.title("ContractLint")
    english = st.selectbox("Язык / Language", ["Русский", "English"]) == "English"

    def tr(ru, en):
        return en if english else ru

    labels = dict(zip(["Авто", "Общий", *PROFILES, *SIDES, "Все", "Высокий", "Средний", "Низкий", "Всего замечаний"],
                      ["Auto", "General", "Supply", "Lease", "Works", "Services", "Both parties",
                       "Customer", "Contractor", "All", "High", "Medium", "Low", "Total findings"]))

    def label_for(value):
        return tr(value, labels[value])

    st.caption(tr("0.3.0  /  Локальная проверка", "0.3.0  /  Local review"))
    st.divider()
    profile = st.selectbox(tr("Тип договора", "Contract type"), ["Авто", "Общий", *PROFILES], key="profile", format_func=label_for)
    side = st.radio(tr("Чьи интересы учитывать", "Review perspective"), SIDES, key="side", format_func=label_for)
    st.caption(tr("Выбор стороны влияет на оценку одностороннего расторжения. Покупатель и арендатор относятся к заказчикам.", "Perspective affects termination risk. Buyers and tenants count as customers."))
    ocr = st.checkbox(tr("Распознавать сканы PDF", "Read scanned PDFs"), key="ocr", help=tr("Windows OCR или Tesseract с русским языком на Linux и macOS.", "Use Windows OCR or Tesseract with Russian data on Linux and macOS."))
    use_ai = st.toggle(tr("Локальная модель Ollama", "Use local Ollama"))
    if use_ai:
        model = st.text_input(tr("Имя локальной модели", "Local model name"))
        st.caption(tr("По кнопке выбранное замечание с цитатой отправится на 127.0.0.1:11434. Используйте локальную модель.", "Requesting a draft sends the finding and quote to 127.0.0.1:11434. Use an offline model."))
    st.divider()
    st.caption(tr("Проверка по текстовым правилам. Результаты требуют ручной проверки и не являются юридическим заключением.", "Rule-based review of Russian contracts. Verify findings manually. This is not legal advice."))

st.title(tr("Проверка договора", "Contract review"))
uploaded = st.file_uploader(tr("Загрузите файл с компьютера", "Upload a Russian-language contract"), type=["pdf", "docx", "txt"], key="upload")
if uploaded:
    name, data = uploaded.name, uploaded.getvalue()
elif st.checkbox(tr("Открыть пример договора", "Try a sample contract"), key="demo"):
    name = tr("Пример.txt", "Sample.txt")
    data = """Договор оказания услуг
1. Предмет договора: консультационные услуги.
2. Цена договора составляет 50 000 рублей.
3.1. Оплата производится в течение 5 рабочих дней после подписания акта.
3.2. Оплата производится в течение 10 рабочих дней после подписания акта.
4. Заказчик вправе отказаться от исполнения договора.
5. За просрочку начисляется штраф.""".encode()
else:
    st.session_state.pop("document", None)
    st.info(tr("Загрузите договор или откройте пример, чтобы увидеть замечания и скачать отчёт.", "Upload a contract or try the sample to review findings and download a report."))
    st.stop()

key = (name, hashlib.sha256(data).digest(), ocr)
if st.session_state.get("document", (None,))[0] != key:
    st.session_state.pop("document", None)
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
rows = analyze_contract(text, kind, side)
st.caption(f"{name}   ·   {label_for(kind)}   ·   {len(text):,} {tr('символов', 'characters')}")
levels = ["Высокий", "Средний", "Низкий"]
for col, label in zip(st.columns(4), ["Всего замечаний", *levels]):
    col.metric(label_for(label), len(rows) if label not in levels else sum(x["severity"] == label for x in rows))

review, source, export = st.tabs([tr("Замечания", "Findings"), tr("Текст договора", "Contract text"), tr("Скачать отчёт", "Download report")])
with review:
    if not rows:
        st.success(tr("По выбранным правилам замечаний нет. Проверьте документ вручную.", "No findings under these rules. Review the document manually."))
    else:
        level = st.selectbox(tr("Уровень риска", "Risk level"), ["Все", *levels], format_func=label_for)
        filtered = [x for x in rows if level in ("Все", x["severity"])]
        if not filtered:
            st.caption(tr("Нет замечаний с таким уровнем риска.", "No findings at this risk level."))
        for i, row in enumerate(filtered):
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
                if use_ai and st.button(tr("Предложить редакцию в Ollama", "Draft with Ollama"), key=f"draft{i}", disabled=not model.strip()):
                    try:
                        st.text(suggest(model.strip(), row))
                    except Exception as exc:
                        st.error(tr("Проверьте запуск Ollama и имя модели.", "Check Ollama and the model name.") + " " + str(exc))
with source:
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
with export:
    if rows:
        st.caption(tr("В отчёт входят все замечания независимо от фильтра.", "Reports include all findings in Russian, regardless of filters."))
        fmt = st.radio(tr("Формат", "Format"), ["DOCX", "PDF", "CSV"], horizontal=True).lower()
        try:
            st.download_button(tr("Скачать отчёт", "Download report"), report(rows, f"{name} · {kind} · {side}", fmt),
                               f"ContractLint.{fmt}", type="primary")
        except Exception as exc:
            st.error(tr("Ошибка экспорта.", "Export failed.") + " " + str(exc))
    else:
        st.caption(tr("Нет замечаний для экспорта.", "No findings to export."))
