# ContractLint

**ContractLint** is an open-source, local-first tool for preliminary contract review. It extracts text from PDF, DOCX and TXT files and checks for common contract sections and selected clause-level risk signals using transparent rules.

> ContractLint is a document-review aid, not legal advice. Findings are heuristic prompts for human review. They do not establish that a clause is legally invalid, missing or unenforceable.

## Features (MVP 0.2)
- Upload PDF, DOCX and TXT documents.
- Extract text locally; no API key or external AI service is required.
- Check for common sections: subject, price, payment, deadlines, liability, termination, dispute resolution and party details.
- Check selected details: payment deadline, acceptance procedure, liability cap, penalty formula and explicitly one-sided unilateral termination wording.
- Export findings to CSV.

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
- Rules are heuristic and can produce false positives and false negatives.
- A missing detected phrase does not prove that a legal clause is absent.
- A detected clause does not mean that it is complete, balanced or legally sufficient.
- Scanned PDFs without a text layer are not OCR-processed.
- The rule set is generic and must be adapted to the governing law, contract type and transaction.
- No document is sent to a third-party AI provider by this MVP.

## Roadmap
- [ ] Add configurable rule packs for contract types and jurisdictions.
- [ ] Improve clause-level evidence and highlight source excerpts.
- [ ] Add OCR for scanned PDFs.
- [ ] Add DOCX report export.
- [ ] Add optional AI providers behind explicit user opt-in.
- [ ] Add multilingual rule packs.

## Contributing
Issues and pull requests are welcome. Please do not submit confidential contracts, personal data or credentials in issues or test fixtures.

## License
MIT. See [LICENSE](LICENSE).
