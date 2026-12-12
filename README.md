# My Home · Urban Company repeat bookings

Why do Urban Company customers do or don't book another service within 90 days of a completed booking, and what
customer-side feature would help? This repo holds both halves of the answer.

| Part | What it is | Live |
|---|---|---|
| **My Home** · `my_home/` | The prototype. Right after a job, the customer sees when that job is next due, the three things their home needs in the next 90 days and why, and adds reminders to their own calendar. They tap what's in the home or describe it in their own words, read by a small AI model trained inside the app (no API key). See `my_home/README.md`. | https://uc-my-home.streamlit.app |
| **Discovery engine** · `run.py`, `engine/`, `app.py` | The research behind it: public customer posts collected, filtered in code, labelled by Gemini and checked by code gates, with a dashboard (Where to act, Research questions, Came back vs lost, Segments, Ask the engine, Browse posts, Quality checks, How it works). | https://uc-discovery.streamlit.app |

- **`AI_EVIDENCE_LOG.md`** records every place AI is used and how each output is checked.
- **`n8n/`** is the n8n workflow behind the collection run, with keys and personal details taken out so anyone can import it and open every node (see `n8n/README.md`).

The rest of this page is about the discovery engine.

The `data/` folder ships with the n8n run already imported: 4,503 posts, with 892 of them coded by Gemini and re-checked by the code gates. The dashboard therefore works straight away, and every new `run.py` run adds to that data.

---

## 1. Run the dashboard on your laptop

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## 2. Add your keys (never commit them)

Copy `.env.example` to `.env` and fill it in:

| Key | Used for | Where to get it |
|---|---|---|
| `GEMINI_API_KEY` | AI labelling + Ask the engine | aistudio.google.com → Get API key |
| `SERPAPI_KEY` | Google Search + finding Reddit threads | serpapi.com → Dashboard |
| `YOUTUBE_API_KEY` | YouTube comments | console.cloud.google.com → YouTube Data API v3 |

The Play Store and the App Store need no key.

## 3. Collect fresh data and code it

```bash
python run.py collect                 # all 5 sources (takes 10-30 min)
python run.py prefilter               # code-only filter, no AI
python run.py label --limit 1500      # Gemini coding + gates; stop/restart any time, it resumes
```

Gemini's free tier has daily limits, so `label` sends 8 posts per call at 10 calls a minute. Change this with `--batch` and `--rpm`. If you hit the daily cap, run the same command again tomorrow: finished posts are cached in `data/cache/`.

## 4. Golden set (20 posts checked by hand)

```bash
python run.py golden          # picks 20 posts at random across sources and writes a labelling sheet
python run.py golden-rerun    # labels those 20 posts with the engine's prompt (engine/label.py)
python run.py relabel         # labels all 892 posts with that prompt, into data/engine_prompt_full_run.csv
python scripts/check_full_run.py   # compares that full run with the labels behind the counts
```

The 20 posts in `data/golden_set.csv` were picked at random across sources (seed 42) before any labelling. Their
labels in `data/golden_labels.csv` were drafted by Claude from the codebook and checked and agreed by me post by post
in a Google Sheet. The Quality checks tab shows the checks on every AI label, then **Golden set results** for the engine's prompt
(`data/golden_rerun.csv`, the same result My Home shows): cases passed, right behaviour and all checks passed,
agreement and Cohen's kappa per field, and every case (G01 to G20, in English) with my label, the AI's label and pass
or fail. Its caption gives the same score for the n8n labels behind the dashboard's counts. Both apps score it with
the same code in `engine/analysis.py`. On all 892 posts the engine's prompt fills in answers the posts don't give
(`scripts/check_full_run.py` shows it), so the counts stay on the n8n labels.

## 5. Put it online (Streamlit Community Cloud, free)

1. Push this folder to a GitHub repo. `.env` and `data/cache/` are ignored by `.gitignore`.
2. Go to share.streamlit.io and sign in with GitHub. Click **Create app**, pick the repo, set the main file to `app.py`, and choose a URL such as `uc-discovery`.
3. Under **Advanced settings → Secrets**, paste:
   ```toml
   GEMINI_API_KEY = "your-key"
   ```
   This turns on "Ask the engine". Without it, the tab shows the matching posts and no AI answer.
4. Deploy. After each new `run.py` run, commit `data/` and push, and the app updates by itself.

## How the pieces fit

```
engine/config.py     brief, sources, search queries, codebook, PM judgement tables
engine/collect.py    Play Store, App Store, Google Search, Reddit, YouTube
engine/prefilter.py  dedupe, length, lookback, InstaHelp / outside-India exclusion
engine/label.py      Gemini coding, one retry, reject
engine/gates.py      allowed values · word-for-word quote · logic checks
engine/analysis.py   every number on the dashboard
engine/ask.py        grounded Q&A with four gates
engine/golden.py     golden set: random pick, labelling sheet, re-run
scripts/import_n8n_seed.py   one-off import of the n8n run
n8n/                 the n8n workflow behind the collection run, safe to import
```

## How I built it

1. **Read the brief and wrote the research questions** into a codebook (`engine/config.py`): what customers expect after a job, what triggers the next need, who they turn to, why they do or don't book again, and the unmet needs behind it.
2. **Collection in n8n**: YouTube, Play Store, App Store, Urban Company's investor reports, Trustpilot, Reddit, Google Search, social media, complaint sites and Quora, India only, with Gemini labelling a sample of posts: 4,503 posts, 892 of them labelled. The workflow is in [`n8n/`](n8n/README.md).
3. **A Python pipeline and this dashboard**, so every step can be re-run, checked and shared: the n8n run is imported, its free-text answers are mapped onto the codebook (audit table in Quality checks), and code quality gates with a retry-then-reject rule check every label.
4. **Analysed the labelled posts in code**: came back vs lost, segments, the repeat-booking tree and the unmet-need score with editable weights.
5. **Checked the AI on a golden set**: 20 posts picked at random across sources; labels drafted by Claude and checked and agreed by me, then compared with the AI. It shows which labels to trust: the n8n labels get 8 of 20 posts right on every answer, the engine's own prompt 12 of 20.
6. **Chose the problem within the brief's rules**: the 'Where to act' tab marks which needs a customer-side change can address (the brief rules out price changes, offers and changes to how professionals are managed), and a view shows where customers go when the next need comes up. With a screener survey, this led to the **My Home** prototype in `my_home/`.
