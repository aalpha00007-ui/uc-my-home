# My Home

A customer-side app for Urban Company customers, built as a course prototype. Live: https://uc-my-home.streamlit.app

## The problem

Most customers' jobs go fine, yet many don't book again within 90 days, because nothing links a good job to the next
need. In public posts that say where people went when the next need came up, only 38% went back to Urban Company
(24 of 64), and 42% of stated triggers were a breakdown (28 of 67). In a screener survey, 5 of 8 Urban Company
customers didn't know when their next AC service, deep clean or pest control was due. Evidence: the
[discovery engine](https://uc-discovery.streamlit.app).

## How to try it

The app opens with a short *How to try it* box and three numbered steps:

1. **The job just done.** Use *an example home from the survey*, or switch to *My own home* and choose the job and city.
   In the Urban Company app both would come from the booking. The scenario is one composite customer built from the
   research, not one real person: a bathroom clean (cleaning is the most common job in the labelled posts and the
   most recent booking for 5 of 8 surveyed customers) in Delhi NCR (the most-mentioned area in the posts, 10, and in
   the survey, 4 of 8), renting (7 of 8), remembering some dates but not others and waiting until something goes wrong
   (5 of 8).
2. **What's in your home.** Tap the appliances (AC, water purifier, geyser, chimney, fabric sofa, washing machine), or
   describe the home in your own words, in English or Hinglish. No dates needed.
3. **Show what's due next.** One button. If there's a description, a small AI model trained inside the app reads it
   first (no API key), fills in the same taps and card answers, and shows a table of what it read with the exact words
   each answer came from, plus *Quality checks: 6 of 6 passed*, the code's re-check of that reading. Then:
   - a summary row: how many things are *Due in the next 90 days*, *Not sure: check the signs*, and *Nothing to book
     now*;
   - **After this job:** the job just done, with when it's next due and a reminder;
   - **Your next 3:** each with the reason, the signs to check, where it sits on Urban Company, and one-tap questions
     that sharpen its date (when it was last done, hard water, pets or kids, frying, how often you like a deep clean,
     with a *Custom* number of months that starts empty);
   - *Remind me* (Google Calendar, or a file for Apple and Outlook) and *Not needed* (with *Undo*) on every card;
     everything else sits in one section below.

The second tab, **How it works and how it's checked**, covers what My Home does and why, what the AI does and doesn't, the
quality checks on every answer, the golden-set results, and the status of the AI reader.

## What it never does

It never books, messages Urban Company or professionals, or acts on an account. It shows no prices or offers and
doesn't scrape Urban Company (section names were read by hand from its public website). It doesn't
push services people don't need:

- If we don't know when something was last done, the item says **Not sure** and lists signs to check, never *Due*.
  Seasonal jobs say when to check (the AC before summer), and the customer can set a reminder for that.
- The card says "No date yet" until the customer answers, and "You don't remember" only after they tap *Don't know*.
- Pest control appears only if the customer has seen pests. Right after a pest-control job, the card points to the
  booking's follow-up visit instead.
- Salon and deep-clean dates follow the customer's own rhythm.
- Water-tank cleaning in a rented home points to the landlord or society.
- Every interval matches the public page it cites (listed in the app under "Where the dates come from").

## How we'd know it works

| | Metric | Why |
|---|---|---|
| North star | Share of customers who book another service within 90 days of a completed job | The goal in the brief |
| Leading | Share who open My Home after a job and set at least one reminder | Useful before 90 days have passed |
| Leading | Share who answer at least one card question | People trust it enough to sharpen it |
| Guardrail | "Not needed" taps per list shown | If it climbs, the list suggests things people don't need |
| Guardrail | Rating of the next job booked from a reminder | A reminder must not lead to worse jobs |

Test: customers who finish a job get My Home or don't, at random (50/50); compare the 90-day repeat rate, with every
metric and guardrail fixed before launch.

## How AI is used

AI reads and labels; code counts and decides.

- **In the app: reading the customer's own words** (`core/reader.py`). A text model (TF-IDF over words and letter
  groups + logistic regression, scikit-learn) is trained when the app starts on `model/home_phrases.csv` (601
  hand-written phrases in 16 groups) and `model/common_words.txt` (2,928 everyday words). It says what each short run
  of words is about; rules read dates and words like "no" or "nahi"; code gates check every answer (allowed values, a
  word-for-word quote, a date only for a thing named next to it, two different answers cancel out, the booking wins),
  and code checks the result again before it's used. No API key, nothing leaves the page.
- **Finding the problem.** Gemini labelled the public posts behind the discovery engine, with code gates on every
  label.
- **No AI in the dates.** The care list is plain rules on purpose: every date must trace back to the customer's
  answers and a public source.

The full record is in [AI_EVIDENCE_LOG.md](../AI_EVIDENCE_LOG.md).

## Checks

Run from this folder:

```
python -m pytest -q tests          # 55 tests: care list, reader, a headless run of the app's steps, golden set = dashboard
python eval/run_describe_eval.py   # the reader on 3 test sets; writes eval/report_describe.json
python eval/run_care_checks.py     # care-list checks; writes eval/report_care.json
```

From the repo root, `python my_home/eval/build_golden_set.py` scores the AI on the golden set (20 research posts, labels
drafted by Claude from the codebook and checked and agreed by me) into `eval/golden_set.csv`, one row per post.
The quality tab shows it as **Golden set results** for the discovery engine's labelling prompt (`data/golden_rerun.csv`):
17 of 20 with relevance and speaker right, 16 of 20 with nothing made up (the AI added nothing the post doesn't say)
and 12 of 20 with every answer right. The n8n labels behind the deck's counts score 19, 15 and 8 of 20; both are
in the evidence log. The discovery dashboard shows the same result, scored by the same code (`engine/analysis.py`).
Four posts not written in English (G01 in Hindi, G04, G08 and G12 in Hinglish) are shown translated, and say so; their
original words are unchanged in `data/golden_labels.csv`.

*Describe your home* reader (blind test in `eval/report_describe_blind.json`):

| Test set | Model | Keyword list instead | Wrong dates |
|---|---|---|---|
| Held out, everyday words, blind (35 descriptions, 97 answers) | 93/97 | 93/97 | 2 |
| Held out, spelling slips, blind (15 descriptions, 27 answers) | 24/27 | 20/27 | 0 |
| Same two sets, current reader (not blind: used for tuning) | 95/97 · 27/27 | 94/97 · 22/27 | 1 · 0 |

Care-list checks where the honest answer is "nothing to book" or "not sure": 9/9 passed (`eval/report_care.json`).
I wrote the test sets myself, so treat these scores as a first check.

## Files

```
app.py                  the app (Try it · How it works and how it's checked)
core/home.py            what the customer tells us, and city seasons
core/care.py            the care list: rules, intervals, public sources
core/reader.py          Describe your home: the in-app model, date rules and code gates
core/ics.py             calendar reminders the customer downloads
core/coverage.py        which Urban Company section each item sits in
model/                  the reader's training phrases and everyday words
eval/                   test sets, eval scripts and their reports
tests/                  unit tests and the headless app run
```

## Keeping the live apps awake

Free Streamlit apps go to sleep after about 12 hours without a visitor. `.github/workflows/keep-awake.yml` opens
this app and the discovery dashboard in a real browser every 6 hours and clicks the wake-up button if one shows.
It can also be run by hand from the repo's Actions tab.

## Run it

```
pip install -r my_home/requirements.txt
streamlit run my_home/app.py
```
