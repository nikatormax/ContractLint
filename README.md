# ContractLint

**ContractLint** is an open-source, local-first tool for preliminary contract review. It extracts text from PDF, DOCX and TXT files and checks for common contract sections using transparent, editable rules.

> ContractLint is a document-review aid, not legal advice. A finding means that a matching phrase was not detected; it does not prove that a clause is legally absent or defective.

## Features (MVP)
- Upload PDF, DOCX and TXT documents.
- Extract text locally.
- Detect potentially missing contract sections: subject, price, payment, deadlines, liability, termination, dispute resolution and party details.
- Export findings to CSV.
- No API key and no external AI service required.

## Run locally

```bash
python -m venv .venv
# Windows:
.venv\\Scripts\\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
streamlit run app.py
```

Open the local URL printed by Streamlit (usually http://localhost:8501).

## Run tests

```bash
pytest -q
```

## Limitations
- Scanned PDFs without a text layer are not OCR-processed.
- Rules are heuristic and may produce false positives and false negatives.
- The current rules are generic and must be adapted to the governing law and contract type.
- No document is sent to a third-party AI provider by this MVP.

## Roadmap
- [ ] Add configurable rule packs for contract types.
- [ ] Add clause-level evidence and text excerpts.
- [ ] Add OCR for scanned PDFs.
- [ ] Add DOCX report export.
- [ ] Add optional AI providers behind explicit user opt-in.
- [ ] Add multilingual rule packs and jurisdiction-specific guidance.

## Contributing
Issues and pull requests are welcome. Please do not submit confidential contracts, personal data or credentials in issues or test fixtures.

## License
MIT. See [LICENSE](LICENSE).
