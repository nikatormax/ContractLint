import hashlib
import re
from html import escape

import streamlit as st

from contractlint.analyzer import PROFILES, SIDES, analyze_contract, detect_type
from contractlint.extract import extract_text
from contractlint.local import suggest
from contractlint.report import report

st.set_page_config(page_title="ContractLint", page_icon="📄", layout="wide")
st.markdown("""<style>
.block-container{max-width:1230px;padding-top:3rem}
mark{background:#ffe7a3;color:#352c18;border-radius:4px}
.source{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.85}
[data-testid="stMetric"]{border:1px solid #82969555;padding:12px 20px;border-radius:14px}
</style>""", unsafe_allow_html=True)
with st.sidebar:
    st.title("ContractLint")
    st.caption("0.3.0  /  Локальная проверка")
    st.divider()
    profile = st.selectbox("Тип договора", ["Авто", "Общий", *PROFILES])
    side = st.radio("Чьи интересы учитывать", SIDES)
    st.caption("Выбор стороны влияет на оценку одностороннего расторжения. Покупатель и арендатор относятся к заказчикам.")
    ocr = st.checkbox("Распознавать сканы PDF", help="Windows OCR или Tesseract с русским языком на Linux и macOS.")
    use_ai = st.toggle("Локальная модель Ollama")
    if use_ai:
        model = st.text_input("Имя локальной модели")
        st.caption("По кнопке выбранное замечание с цитатой отправится на 127.0.0.1:11434. Используйте локальную модель.")
    st.divider()
    st.caption("Проверка по текстовым правилам. Результаты требуют ручной проверки и не являются юридическим заключением.")

st.title("Проверка договора")
uploaded = st.file_uploader("Загрузите файл с компьютера", type=["pdf", "docx", "txt"])
if uploaded:
    name, data = uploaded.name, uploaded.getvalue()
elif st.checkbox("Открыть пример договора"):
    name = "Пример.txt"
    data = """Договор оказания услуг
1. Предмет договора: консультационные услуги.
2. Цена договора составляет 50 000 рублей.
3.1. Оплата производится в течение 5 рабочих дней после подписания акта.
3.2. Оплата производится в течение 10 рабочих дней после подписания акта.
4. Заказчик вправе отказаться от исполнения договора.
5. За просрочку начисляется штраф.""".encode()
else:
    st.session_state.pop("document", None)
    st.info("Загрузите договор или откройте пример, чтобы увидеть замечания и скачать отчёт.")
    st.stop()

key = (name, hashlib.sha256(data).digest(), ocr)
if st.session_state.get("document", (None,))[0] != key:
    st.session_state.pop("document", None)
    try:
        with st.spinner("Читаем документ…"):
            st.session_state.document = (key, extract_text(name, data, ocr))
    except Exception as exc:
        st.error(f"Не удалось прочитать документ. {exc}")
        st.stop()
text = st.session_state.document[1]
if not re.sub(r"\[Страница \d+ без текста\]", "", text).strip():
    st.error("Текст не найден. Для PDF попробуйте включить распознавание сканов.")
    st.stop()
if re.search(r"\[Страница \d+ без текста\]", text):
    st.warning("Часть страниц не распознана. Проверьте пропуски в тексте.")
kind = detect_type(text) if profile == "Авто" else profile
rows = analyze_contract(text, kind, side)
st.caption(f"{name}   ·   {kind}   ·   {len(text):,} символов")
levels = ["Высокий", "Средний", "Низкий"]
for col, label in zip(st.columns(4), ["Всего замечаний", *levels]):
    col.metric(label, len(rows) if label not in levels else sum(x["severity"] == label for x in rows))

review, source, export = st.tabs(["Замечания", "Текст договора", "Скачать отчёт"])
with review:
    if not rows:
        st.success("По выбранным правилам замечаний нет. Проверьте документ вручную.")
    else:
        level = st.selectbox("Уровень риска", ["Все", *levels])
        filtered = [x for x in rows if level in ("Все", x["severity"])]
        if not filtered:
            st.caption("Нет замечаний с таким уровнем риска.")
        for i, row in enumerate(filtered):
            with st.container(border=True):
                st.subheader(row["Раздел"])
                st.caption(row["severity"] + " риск" + ("  ·  п. " + row["Пункт"] if row["Пункт"] else ""))
                st.text(row["Замечание"])
                if row["Фрагмент"]:
                    st.code(row["Фрагмент"], language=None, wrap_lines=True)
                st.write(row["Рекомендация"])
                if row["Вариант"]:
                    st.info("Возможная редакция · " + row["Вариант"])
                if use_ai and st.button("Предложить редакцию в Ollama", key=f"draft{i}", disabled=not model.strip()):
                    try:
                        st.text(suggest(model.strip(), row))
                    except Exception as exc:
                        st.error(f"Проверьте запуск Ollama и имя модели. {exc}")
with source:
    st.caption("Выделены цитаты из замечаний. У пропущенных условий цитат нет.")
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
        st.caption("В отчёт входят все замечания независимо от фильтра.")
        fmt = st.radio("Формат", ["DOCX", "PDF", "CSV"], horizontal=True).lower()
        try:
            st.download_button("Скачать отчёт", report(rows, f"{name} · {kind} · {side}", fmt),
                               f"ContractLint.{fmt}", type="primary")
        except Exception as exc:
            st.error(f"Ошибка экспорта. {exc}")
    else:
        st.caption("Нет замечаний для экспорта.")
