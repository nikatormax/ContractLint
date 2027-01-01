import pandas as pd
import streamlit as st
from contractlint.extract import extract_text
from contractlint.analyzer import analyze_contract

st.set_page_config(page_title="ContractLint", page_icon="📄", layout="wide")
st.title("ContractLint")
st.caption("Локальная проверка договоров: типовые риски, пропущенные условия и экспорт замечаний.")

with st.sidebar:
    st.header("О проекте")
    st.write("MVP 0.2.0 · Python · Open Source")
    st.info("Результат автоматической проверки не является юридическим заключением. Все замечания нужно проверить вручную.")

uploaded = st.file_uploader("Загрузите договор", type=["pdf", "docx", "txt"])
if uploaded:
    try:
        text = extract_text(uploaded.name, uploaded.getvalue())
        if not text.strip():
            st.error("Не удалось извлечь текст. Возможно, PDF содержит только сканированные изображения.")
            st.stop()

        st.success(f"Текст извлечён: {len(text):,} символов.")
        with st.expander("Посмотреть извлечённый текст"):
            st.text_area("Текст договора", text, height=260)

        if st.button("Проверить договор", type="primary"):
            st.session_state["findings"] = analyze_contract(text)
            st.session_state["filename"] = uploaded.name

        if "findings" in st.session_state:
            findings = st.session_state["findings"]
            st.subheader("Результаты проверки")
            if not findings:
                st.success("По текущему набору правил замечаний не найдено. Это не подтверждает отсутствие юридических рисков.")
            else:
                counts = pd.Series([x["severity"] for x in findings]).value_counts()
                c1, c2, c3 = st.columns(3)
                c1.metric("Высокий риск", int(counts.get("Высокий", 0)))
                c2.metric("Средний риск", int(counts.get("Средний", 0)))
                c3.metric("Низкий риск", int(counts.get("Низкий", 0)))
                st.dataframe(
                    pd.DataFrame(findings)[["Уровень риска", "Раздел", "Замечание", "Рекомендация", "Фрагмент"]],
                    use_container_width=True,
                    hide_index=True,
                )
                csv = pd.DataFrame(findings).to_csv(index=False).encode("utf-8-sig")
                st.download_button("Скачать замечания CSV", csv, "contractlint_findings.csv", "text/csv")
    except Exception as exc:
        st.error(f"Ошибка обработки файла: {exc}")
else:
    st.markdown("""
    **Поддерживаемые форматы:** PDF с текстовым слоем, DOCX и TXT.

    **Проверки MVP 0.2:** наличие основных разделов, срок оплаты, порядок приёмки,
    предел ответственности, формула неустойки и баланс явно выраженных прав на расторжение.
    """)
