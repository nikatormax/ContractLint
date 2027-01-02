# ContractLint

[![Tests](https://github.com/nikatormax/ContractLint/actions/workflows/tests.yml/badge.svg)](https://github.com/nikatormax/ContractLint/actions/workflows/tests.yml)
[![Version](https://img.shields.io/badge/version-0.7.0-17695e)](CHANGELOG.md)
[![MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

[Русский](README.md) · 0.7.0 · [MIT](LICENSE)

A local PySide6 desktop app and Streamlit interface for reviewing Russian-language contracts. Upload a PDF, DOCX or TXT file or try the built-in sample. Switch to English in the sidebar for translated controls and findings. Rules, sample documents, suggested wording and exports are in Russian.

![Desktop review](docs/desktop-dark.png)

## Desktop

Drop a file or press Ctrl+O (long PDF/OCR reads can be canceled). Select a finding to jump to the matching passage (scoped by clause number when available) or request an anonymized local **Ollama draft**. Use F4 / Shift+F4 to navigate and Ctrl+F to search findings. **Passport** shows the extracted contract card (exportable to XLSX, DOCX, JSON) and a penalty calculator. **Doc set / Batch** cross-checks a related document set (Contract + Spec + Addendum + UPD/Invoice) or builds a multi-file XLSX risk registry. **Compare** exports a draft protocol in DOCX, PDF or XLSX, **Company profile** opens a visual rule editor, **Anonymize** masks sensitive entities, and **Export** writes findings to PDF, DOCX, CSV, or a copy of the original DOCX with Word comments or OOXML Track Changes.

History is opt-in. Save review asks before storing the filename, extracted text, profile, perspective and findings in a local SQLite file (unencrypted by default, or encrypted with AES-256-GCM via **Encrypt with password**; typically `%LOCALAPPDATA%\ContractLint\reviews.sqlite3` on Windows). Select an entry to restore or delete it. Closing a file or uninstalling leaves saved history intact.

## Web interface

![English review](docs/english.png)

[Services sample](examples/services.txt) · [Supply sample](examples/supply.txt) · [Highlighted text](docs/source.png)

## Compare two versions

Open the sample, select **Compare versions**, then **Compare with sample revision**. The [revision](examples/services-v2.txt) changes two lines, adds two and removes one. Upload it as the main file to review its risks. Download the comparison protocol in DOCX, PDF or XLSX and check the paired lines before filling in the decisions column. Blank lines and repeated spaces are ignored. Release 0.7.0 matches wording, numbered clauses, extracted table rows and renumbered annexes, and summarizes changes in price, VAT, advance, payment terms, penalties, warranty and jurisdiction. Verify complex or split clauses manually. [Roadmap in Russian](ROADMAP.md).

![Comparison](docs/compare.png)

Local checks cover labelled Russian tax and registration check digits, BIK/bank account check digits, inconsistent IDs directly following a party role, numeric date ranges, whole ruble amounts with parenthesized words, placeholders (excluding signature lines), fee mentions, explicit internal clause references and company profiles. Load a JSON profile with **Company profile** on the desktop or in the web sidebar to set limits for advance, payment term, warranty and penalty, prohibit auto-renewal and list required or prohibited wording. See [company-profile.json](examples/company-profile.json). No external registry lookup is performed.

## Windows x64 installer

Download **ContractLint-Setup-x64.exe** from [Releases](https://github.com/nikatormax/ContractLint/releases/tag/v0.7.0). It is unsigned. Compare the SHA-256 digest with SHA256SUMS.txt. Confirm with **y** to download Python and packages. Open ContractLint from Start. To uninstall, stop the app, remove the shortcut and the folder `%LOCALAPPDATA%\ContractLint-0.7.0`. Keep any saved reports separately.

## Quick start

Use Python 3.11 or 3.12. On Windows, run these commands in the project directory.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\ContractLint.cmd
```

Double-click **ContractLint.cmd** for desktop or **ContractLint-Web.cmd** for Streamlit and Ollama. On Linux and macOS use

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m contractlint.desktop
# For the web UI instead of the previous command
.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1 --browser.gatherUsageStats false
```

For the web UI open [localhost](http://127.0.0.1:8501). Stop with Ctrl+C.

## Review workflow

- Check the automatically selected profile or choose supply, lease, works, services or general review. Profiles add delivery, property return, warranty or completion evidence checks.
- Choose a side to raise the severity when only the counterparty appears to have an express termination right.
- Review section coverage, acceptance, payment timing, penalties, liability and termination. The sample contains competing payment deadlines in clauses 3.1 and 3.2.
- Inspect highlighted excerpts and suggested wording. Fill in bracketed placeholders manually. Export all findings, regardless of the severity filter, as CSV, DOCX or PDF. PDF needs Arial or DejaVu Sans.
- For PDF pages without text, enable OCR. Install Russian OCR on Windows or Tesseract with Russian data on Linux/macOS. Check recognized numbers against the original.

## Privacy and limitations

Optional Ollama suggestions send the selected finding and excerpt to 127.0.0.1:11434/api/generate only when requested. Use an installed offline model and check server settings before processing sensitive data. Suggestions disappear on rerun and are excluded from reports. Exports may include sensitive excerpts.

Heuristics can miss terms or flag unrelated clauses. Only deadlines with matching trigger phrases and day types are compared. Missing sections have no excerpt. Line breaks, negations and complex numbering can affect results. Review every finding manually. This tool does not provide legal advice.

Run `python -m pytest -q` in the activated environment. Use synthetic data in tests and issues.

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Changelog](CHANGELOG.md)
