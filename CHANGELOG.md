# Changelog

## 0.7.0

Крупное обновление: паспорт договора и калькулятор неустойки, сверка комплекта документов и пакетный реестр рисков, арифметическая проверка таблиц, оценка асимметрии условий по стороне, детализация правок/комментариев Word и экспорт предлагаемых правок в режиме Track Changes.

- Extract a structured **Contract Passport** (number, date, parties, INN/KPP, signers, price, VAT, advance, payment/delivery terms, warranty, penalty, auto-renewal, jurisdiction, annexes) with XLSX, DOCX, and JSON export, plus an interactive **Penalty Calculator** with grace days and caps.
- Cross-check **Document Sets** (Contract + Specification + Addendum + UPD/Act/Invoice) for contract numbers, INNs, bank accounts, VAT rates, and item quantities (accounting for addenda), and run **Batch Reviews** across multiple files with XLSX risk registry export.
- Verify **price table arithmetic** (`price × qty`, subtotals, VAT %, and grand totals), evaluate **perspective-aware risk asymmetry** (asymmetric penalty caps, unilateral set-off, one-sided exit fees, and Art. 406.1 tax indemnities), show **detailed DOCX Track Changes** (deleted/inserted snippets, author, date) and leftover **Word comments**, and export suggested redactions as native OOXML **Track Changes (`<w:del>`/`<w:ins>`)**.
- Add visual Company Profile editors in both Desktop and Web UIs, cooperative PDF/OCR **Cancel** and anonymized **Ollama drafts** in the Desktop client, unified `__version__`, `.gitattributes`, and Node 24 GitHub Actions (`v7`/`v8`).

## 0.6.2

Улучшения по результатам проверки реальных многостраничных договоров поставки: поддержка правок рецензирования Word (Track Changes), точное распознавание `ИНН/КПП` и ФИО в косвенных падежах, устранение ложных срабатываний на потолках неустойки и блоках подписей.

- Extract inserted text (`<w:ins>`) and skip deleted text (`<w:del>`) in DOCX Track Changes instead of dropping edited runs, and flag unaccepted Word edits as high-risk findings (`track_changes`).
- Validate and anonymize slash-formatted `ИНН/КПП` pairs, oblique-case full names, and signer initials (`А.А. Петров`).
- Exclude legal entity forms («Общество с ограниченной ответственностью») from matching the Liability section, anchor missing liability cap warnings to the Liability heading, and suppress false-positive `penalty_amount`, `custom_penalty` cap (`не более X%`), and filled signature `placeholder` warnings.

## 0.6.1

Исправления точности списков Word, криптографии истории, корпоративных профилей в обоих интерфейсах и производительности веб-версии.

- Parse `numbering.xml` in DOCX files so bullet lists receive no fake clause numbers and numbered lists preserve Word's format (`1.`, `а)`, `I.`, `%1.%2.`, `startOverride`).
- Add JSON company profile loading, schema validation, English translations, and bundled `examples/company-profile.json` to both Desktop and Web interfaces, while avoiding false positives on one-time fines and non-payment deadlines.
- Replace custom history encryption with standard AES-256-GCM (`cryptography`, PBKDF2-HMAC-SHA256, 600k iterations), encrypt saved filenames as well as contract text and findings, and expose opt-in password encryption in the Desktop UI.
- Cache annotated DOCX and comparison DOCX/PDF/XLSX exports in Streamlit and update Windows installer paths to `0.6.1`.

## 0.6.0

Полноценный релиз этапа 1 и расширенных проверок: улучшенное сравнение редакций, экспорт в PDF/XLSX и комментарии Word, локальное обезличивание, корпоративные профили и шифрование истории.

- Align renumbered clauses, table rows, and renumbered annexes; summarize price, VAT, advance, payment term, penalty, warranty, and jurisdiction changes by perspective.
- Export comparison protocols to DOCX, PDF, and XLSX, and attach findings as native Word comments in a copy of the original DOCX.
- Add DOCX auto-numbering and nested table extraction, CBR BIK/account check-digit validation, advance vs. final payment context, customizable JSON company profiles, local entity anonymization, and optional passphrase encryption for local history.
- Add findings search (`Ctrl+F`) and OCR page progress in the desktop client, plus report caching and optional Ollama anonymization in the web app.

## 0.6.0-beta.2

- Fix crashes on empty CSV exports, uninitialized SQLite history files, unknown rule/profile keys, and active asyncio loops in Windows OCR.
- Improve DOCX merged/multiline table cell extraction, UTF-16/KOI8-R TXT decoding, abbreviation-aware clause splitting, spaced identifier validation, and signature line placeholder filtering.
- Fix dark-theme comparison header contrast, preserve active review when deleting other history entries, scope desktop quote lookup by clause number, cache Streamlit report generation, and add `ruff` check to CI.

## 0.6.0-beta.1

Предварительная версия. Сравнение учитывает перенос и перенумерацию пунктов, показывает изменение срока оплаты. Проверяйте сопоставление вручную. Установщик Windows x64 требует интернета и не имеет цифровой подписи.

- Compare clauses and paragraphs by text and topic, match table rows by identifying cell and keep numbered annexes separate.
- Show relative moves, renumbering and comparable payment periods in both interfaces and draft DOCX files. Preserve the existing compare() pairs and saved reviews.

## 0.5.0

- Native PySide6 desktop client with Russian and English controls, light and dark themes and drag-and-drop.
- Jump to quoted passages by selecting a finding or using F4 and Shift+F4.
- Save, restore and delete local snapshots. History is opt-in and unencrypted.
- Compare versions and export reports. The Streamlit interface remains available through ContractLint-Web.cmd.

Установщик Windows x64 запускает настольную версию. Требуется интернет, файл без цифровой подписи. Для браузера и Ollama доступен ContractLint-Web.cmd. История сохраняется только по подтверждению, без шифрования.

## 0.4.0

- Compare revisions side by side, highlight changed words and download a draft comparison in Word.
- Review source text and findings together in Russian or English.
- Flag inconsistent amounts, dates, identifiers, missing clause references, possible extra fees and unfilled fields.

Вкладка «Сравнение редакций» показывает изменения и позволяет скачать проект протокола разногласий. Для установки на Windows x64 скачайте ContractLint-Setup-x64.exe. Установщик без подписи, требуется интернет. Для этой версии создаётся отдельный ярлык ContractLint 0.4.0.

## 0.3.0

- Review Russian contracts with English or Russian controls and findings. Inspect highlighted excerpts and numbered clauses.
- Compare payment periods, handle explicit negations and review termination rights from either side.
- Choose a supply, lease, works or services profile. Try two synthetic documents.
- Read scanned pages using Windows OCR or Tesseract. Export findings as PDF, DOCX or CSV.
- Request optional wording suggestions from a local Ollama server.

### Windows x64

Download **ContractLint-Setup-x64.exe** and confirm with **y**. This unsigned online installer downloads Python 3.12 and dependencies, creates a Start menu shortcut and starts the local app. Reports and contract wording are in Russian.

Для Windows x64 скачайте **ContractLint-Setup-x64.exe** и подтвердите установку клавишей **y**. Установщик без цифровой подписи загружает Python и зависимости, создаёт ярлык в меню «Пуск» и запускает приложение. Требуется интернет.
