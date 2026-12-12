# Urban Company Repeat Booking Discovery Engine + My Home

The question behind this repo: **why do Urban Company customers do or don't book another service within 90 days of
a completed booking, and which unmet needs count most?** The discovery engine reads public customer posts to find out,
and its findings led to **My Home**, the customer-side prototype in `my_home/`.

Every quote is one customer's own account, not checked with Urban Company. The engine points to where to look; it
can't measure the repeat rate itself.

| Part | What it is | Live |
|---|---|---|
| **Discovery engine** · `run.py`, `engine/`, `app.py` | Public customer posts collected, filtered in code, labelled by Gemini and checked by code gates. Dashboard tabs: Where to act, Research questions, Came back vs lost, Segments, Ask the engine, Browse posts, Quality checks, How it works. | https://uc-discovery.streamlit.app |
| **My Home** · `my_home/` | Right after a job, the customer sees when that job is next due, the three things their home needs in the next 90 days and why, and adds reminders to their own calendar. A small model trained inside the app reads the customer's own words (no API key). See `my_home/README.md`. | https://uc-my-home.streamlit.app |

`AI_EVIDENCE_LOG.md` records every place AI is used and how each output is checked.

## The engine, step by step

| Step | Done by | Result |
|---|---|---|
| 1. Collect | n8n workflow (`n8n/`), public sources, no login, India only: Play Store and App Store reviews, YouTube comments, Trustpilot, Reddit through Google searches, Google results, social posts, complaint sites, Quora and Urban Company's investor documents. Authors kept only as one-way hashes. | 5,087 posts → 4,503 unique, in `data/records.csv` |
| 2. Filter | Code: remove repeats, posts that are too short or older than 365 days, InstaHelp and posts from outside India | 2,754 home-service candidates |
| 3. AI labels | Gemini labels each post on a 16-field codebook built from the brief's questions (`engine/config.py`), with a word-for-word quote | 892 labels in `data/coded.csv` |
| 4. Quality gates | Every label: allowed values only, the quote must be in the post, labels must agree with each other. One retry, then rejected and left out. | 875 kept, 17 rejected |
| 5. Analysis | Code, not the AI: label shares, came back vs lost, segments, the repeat-booking tree and a score per unmet need | every number on the dashboard (`engine/analysis.py`) |
| 6. Golden set | 20 posts picked at random across sources; labels drafted by Claude, checked and agreed by me; agreement and Cohen's kappa per field | `data/golden_labels.csv`, shown in both apps |
| 7. Ask the engine | Gemini answers a question only from the posts that match it; code checks that the question is in scope, enough posts back it, every quote is word for word, and no number comes from the AI | the dashboard's Ask the engine tab |

Each unmet need gets a score: how often it comes up × how often it comes from customers who lost the repeat × extra
weight when the job itself went fine × how much a product change could fix it. The dashboard's sliders change every
part.

## Run it

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py                  # dashboard; data/ ships with the n8n run already imported

python run.py collect                 # fresh data from all 5 sources (10-30 min)
python run.py prefilter               # code-only filter, no AI
python run.py label --limit 1500      # Gemini labels + gates; stop and restart any time, it resumes
```

Keys go in `.env` (copy `.env.example`; never commit it): `GEMINI_API_KEY` (labels and Ask the engine,
aistudio.google.com), `SERPAPI_KEY` (Google Search and Reddit threads, serpapi.com) and `YOUTUBE_API_KEY` (YouTube
comments, console.cloud.google.com). The Play Store and the App Store need no key. Gemini's free tier has daily limits,
so `label` sends 8 posts per call at 10 calls a minute (`--batch`, `--rpm`); finished posts are cached in `data/cache/`.

## Checking the AI by hand (golden set)

1. `python run.py golden` picks 20 posts at random across sources (seed 42), before any labelling, and writes a
   labelling sheet.
2. The labels in `data/golden_labels.csv` were drafted by Claude from the codebook, then checked and agreed by me post
   by post in a Google Sheet.
3. `python run.py golden-rerun` labels the same 20 posts with the engine's prompt (`engine/label.py`) into
   `data/golden_rerun.csv`. Both apps score it with the same code: relevance and speaker right, nothing made up,
   every answer right, and agreement and kappa per field. The n8n labels behind the counts agree on 91 of 112 answers; the engine's prompt
   on 102 of 112.
4. `python run.py relabel` labels all 892 posts with that prompt (`data/engine_prompt_full_run.csv`), and
   `python scripts/check_full_run.py` shows why the counts stay on the n8n labels: it fills in answers the posts don't
   give.

## Putting it online

At share.streamlit.io, create an app from this repo with main file `app.py` (and a second one with
`my_home/app.py`). Under Advanced settings → Secrets, set `GEMINI_API_KEY` to turn on Ask the engine; without it the
tab shows the matching posts and no AI answer. My Home needs no key. After each `run.py` run, commit `data/` and push.

## Tests

`python -m pytest my_home/tests` runs 55 tests: the care list, the reader, the app run headless through its steps, and a
check that My Home's golden-set numbers match the dashboard's.

## Code map

```
engine/config.py     brief, sources, search queries, codebook, PM judgement tables
engine/collect.py    Play Store, App Store, Google Search, Reddit, YouTube
engine/prefilter.py  dedupe, length, lookback, InstaHelp / outside-India exclusion
engine/label.py      Gemini labels, one retry, reject
engine/gates.py      allowed values · word-for-word quote · logic checks
engine/analysis.py   every number on the dashboard
engine/ask.py        Ask the engine, with four gates
engine/golden.py     golden set: random pick, labelling sheet, re-run
scripts/             n8n import, full-run check, keep-awake ping
n8n/                 the n8n workflow behind the collection run, safe to import
my_home/             the My Home prototype, its model, evals and tests
```

## Limitations

Public posts over-represent complaints, and customers who quietly stop booking rarely post. City, household and how
the customer found Urban Company are seldom stated. A post's date isn't a booking date, so the engine shows where to
look but can't measure the 90-day repeat rate; the survey and Urban Company's own data have to confirm it. The golden
set is small and was not blind. 1,862 candidates are not labelled yet.
