# compare-meds

Streamlit app showing two medicines' FDA labels side by side, for pharmacy and nursing students.
Data: openFDA drug label API (https://api.fda.gov/drug/label.json).

## Rules
- Show label text exactly as the source gives it. Never summarize, reword, trim or correct it.
- Never say which medicine is safer or better, or that two can be taken together.
- A missing field shows "Not found in this label", never "no risk".
- Every page says "Demo project, not medical advice."
- No patient data: don't ask for it, store it or log it.
- Never commit API keys. An optional key comes from OPENFDA_API_KEY or `.streamlit/secrets.toml` (gitignored).
- No AI or ML in version 1.

## Fields
Product: `openfda.brand_name`, `generic_name`, `manufacturer_name`, `product_type`, `route` (all under `openfda`); `set_id` and `effective_time` are top-level.

Compare, in this order:
1. Warnings: `boxed_warning`, `warnings`, `warnings_and_cautions`, `contraindications`, `do_not_use`, `stop_use`, `ask_doctor`, `when_using`
2. Interactions: `drug_interactions`, `ask_doctor_or_pharmacist`
3. Active ingredient: `active_ingredient`, else `openfda.substance_name`
4. Uses: `purpose`, `indications_and_usage`
5. Dosage: `dosage_and_administration`
6. Side effects: `adverse_reactions`
7. Pregnancy: `pregnancy_or_breast_feeding`, `pregnancy`

## Data notes
- Field values are lists. Show every item, and show every field under its own heading even if text repeats.
- Label text can contain `*` and `<`. Render it as plain text, never Markdown or HTML.
- HTTP 404 with code `NOT_FOUND` means an empty search. Show "No match found", not an error.
- Many labels lack brand and generic names, so an empty search doesn't mean the medicine doesn't exist.

## Structure
- `fda_client.py`: API search and errors. No Streamlit imports.
- `sections.py`: pure functions that pick out fields.
- `app.py`: UI only.
- `tests/`: must pass without network access. `tests/fixtures/` holds real, unedited labels.

## Commands
- Run: `streamlit run app.py`
- Test: `pytest`

## Workflow
Build in stages and stop after each. The user runs and commits.
