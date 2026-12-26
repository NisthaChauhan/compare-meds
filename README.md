# compare-meds

Shows two medicines' FDA labels side by side, for pharmacy and nursing students. An optional question box finds the closest text in each label.

**Demo project, not medical advice.**

## What it does

- Searches FDA drug labels by brand or generic name.
- Shows warnings, interactions, active ingredient, uses, dosage, side effects and pregnancy text side by side.
- Finds label passages close in meaning to a question, and shows them word for word.
- Links each label to its full version on DailyMed.

It never writes an answer, summarizes a label, or says which medicine to choose.

## Run it

You need Python 3.12.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

The first question downloads the search model (about 90 MB), so it takes longer.

No API key is needed. If you reach openFDA's request limit, get a free key from [openFDA](https://open.fda.gov/apis/authentication/) and set it as `OPENFDA_API_KEY`. Never commit it.

## How "Ask the label" works

1. Each selected label is split into passages. Over-the-counter warnings are split at standard phrases such as "Ask a doctor before use if". Other text is split at sentence ends, and bullets stay with their lead-in.
2. Passages too long for the model are divided, and the lead-in is repeated. Nothing is cut off.
3. A small model, [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), turns the question and the passages into numbers that represent meaning. Long passages are also scored in short stretches, so one relevant phrase is not lost.
4. The three closest passages for each medicine are shown with their field names. Passages scoring below 0.36 are left out.

The model only compares text. It runs inside the app, so questions are not sent to an AI service. The app does not save or log them.

## How well it works

Fifteen questions were written and reviewed before scoring. A hit means the expected sentence was in the top three passages.

| Method | Hits |
|---|---|
| Search by meaning, as shown on the page | 11 of 15 (73%) |
| Search by meaning, without the minimum score | 14 of 15 (93%) |
| Simple keyword search | 5 of 15 (33%) |

This is a small test, and the questions were not written by students. The keyword search is basic and does not match related words such as "patient" and "patients".

The minimum score was chosen on separate practice questions about other labels. There, 0.36 showed the expected text for 28 of 30 questions, and showed unrelated text for 4 of 28 questions the label could not answer.

```bash
python -m evaluation.evaluate          # the 15 final questions
python -m evaluation.check_min_score   # the practice questions (needs internet)
```

## Limits

**Search by meaning**

- It can miss important text. "No close match found" does not mean the label says nothing about the topic. In the test, it hid the right passage for three questions, including one about giving Advil to an 8 year old.
- It can show related but incomplete text. Asked how often blood testing is needed when starting warfarin, it found the advice on testing every 1 to 4 weeks, but not the advice to test daily at first.
- Always read the full label.

**Label data**

- openFDA removes most bullets and tables, so some text runs together. DailyMed has the original layout.
- Many labels in openFDA have no brand or generic name, so name search cannot find them.
- Each search lists only the first 25 matches.
- "Not found in this label" means that field is empty. It says nothing about risk.
- Prescription labels often repeat the same text in several fields.

## Tests

```bash
pytest
```

The tests use saved labels and a fake model, so they need no internet access.

## Deploy to Streamlit Community Cloud

1. Push the project to GitHub.
2. Sign in at [share.streamlit.io](https://share.streamlit.io) with GitHub and choose **Create app**.
3. Select this repository, the `main` branch and `app.py`.
4. Open **Advanced settings** and choose Python **3.12**.
5. Choose **Deploy**, then ask a question in the app to confirm that the model loads.

To use an openFDA key, add `OPENFDA_API_KEY = "your-key"` under **Secrets** in the app's settings.

`requirements.txt` installs the CPU-only version of PyTorch on Linux to save space. The app used about 920 MB of memory on a Mac with two labels loaded. Community Cloud allows [between 690 MB and 2.7 GB](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app), so memory is the first thing to check if the app stops.

## Files

| File | Purpose |
|---|---|
| `app.py` | The page |
| `fda_client.py` | Searches openFDA and handles errors |
| `sections.py` | Picks out the label fields to compare |
| `search.py` | Splits labels and finds the closest passages |
| `evaluation/` | Questions and scoring scripts |
| `tests/` | Tests and saved sample labels |

Data: [openFDA drug label API](https://open.fda.gov/apis/drug/label/).
