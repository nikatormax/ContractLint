# ContractLint

[Русский](README.md) · 0.3.0 · [MIT](LICENSE)

A local Streamlit interface for reviewing Russian-language contracts. Upload a PDF, DOCX or TXT file or try the built-in sample. The interface and analysis rules are in Russian.

## Quick start

Use Python 3.11 or 3.12. On Windows, run these commands in the project directory.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\ContractLint.cmd
```

Double-click **ContractLint.cmd** for subsequent launches. On Linux and macOS use

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1 --browser.gatherUsageStats false
```

Open [localhost](http://127.0.0.1:8501). Stop with Ctrl+C.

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
