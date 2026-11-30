# AI Evidence Log · Urban Company repeat bookings

Where AI was used in this project, what it was allowed to do, how each output was checked, and what changed because
of the checks. Every number here comes from the files in this repo. Last updated 30 Nov 2026.

- Discovery engine (dashboard): https://uc-discovery.streamlit.app
- My Home (MVP): https://uc-my-home.streamlit.app

## 1. The rule for every AI step

AI reads, labels and routes. **Code counts.** No number on the dashboard, in the MVP or in the deck was written by a
model: every count is computed in `engine/analysis.py` or `helper/eval/run_eval.py` from saved labels.

| Step | Model | What the AI does | What it may not do |
|---|---|---|---|
| Label posts (discovery engine) | Gemini (n8n run, 24 Nov 2026; `run.py label` for new runs) | Codes each post on 16 fields and copies a word-for-word quote | Invent values outside the codebook, paraphrase quotes, guess city, age or household |
| Group free-text answers from the n8n run | Claude (in session, seed data only) | Maps 439 free-text answers onto the codebook | Change a label without a logged reason (audit table in the dashboard's Quality checks tab) |
| Ask the data (dashboard) | Gemini | Answers a question from retrieved posts | Write numbers, make claims without a quote found in a post, answer off-topic questions |
| Pick a tool (My Home) | Gemini, with a trained text model as backup | Chooses triage, due, checklist or coverage | Handle safety or booking, price and contact requests: rules decide those before any model |
| Match a problem (My Home) | Trained text model | Matches the customer's words to 24 common problems | Diagnose; it only gives safe checks and says who to call |
| Build the code and write-ups | Claude (coding assistant) | Wrote code and text with me; commits are co-authored | Produce any figure: figures come from the code above |

## 2. Discovery engine: labelling and its checks

**Pipeline.** 5,087 posts from 10 sources (India, past 365 days) → 4,503 unique → 2,754 home-service candidates
(dropped: 915 too short, 633 older than a year, 192 InstaHelp, 9 outside India) → 892 coded by Gemini.

**Prompt rules** (`engine/label.py`): temperature 0, JSON schema with only codebook values, "copy 6–30 words EXACTLY
as written", "use Not stated unless the post says it", "you do not give advice; you only label".

**Code gates on every output** (`engine/gates.py`):

| Gate | Check |
|---|---|
| 1. Allowed values | Every field uses a codebook value |
| 2. Exact quote | The quote appears word for word in the post |
| 3. Logic | Labels don't contradict each other (e.g. "nothing went wrong" with "poor job") |

A failing output gets one retry with the reasons; still failing → rejected and left out of every number.
**Result: 875 passed first time, 17 rejected.** 577 posts were relevant and in scope; 546 written by customers.

**Golden set** (`data/golden_labels.csv`): 20 posts picked at random across sources (seed 42) before any labelling.
The labels were drafted in session with Claude, which could see the AI's labels, so the draft was not blind; I then
checked every row against the post itself and confirmed all 20 on 29 Nov 2026.

| Field | Agreement | Cohen's kappa |
|---|---|---|
| Relevant | 95% | 0.89 |
| Speaker | 100% | 1.00 |
| Category | 83% | 0.79 |
| Went wrong | 83% | 0.71 |
| Unmet need | 75% | 0.64 |
| Return status | 75% | −0.06 |
| Primary theme | 42% | 0.36 |

**What the checks changed**
- The AI put 5 posts I read as "happy, no reason to switch" into "Other". Happy customers are undercounted, so the
  posts lean towards complaints; the deck says so.
- Return status: only 2 of the 20 posts say whether the customer came back, and the AI marked both "Not stated"
  (kappa −0.06). So the came-back-versus-lost split is shown as a lead, and the screener survey asked customers
  directly.
- 2 posts were moved to InstaHelp by hand and excluded (`data/corrections.csv`, with reasons).

**Ask the data** (`engine/ask.py`) runs four gates: scope, at least 5 matching posts, every claim backed by a quote
found word for word, and no numbers written by the model. If a gate fails, the user sees the posts, not an AI answer.

## 3. My Home (MVP): routing and its checks

**How a question is routed** (`helper/core/router.py`):
1. Safety words (gas smell, sparks, shock, smoke, and Hinglish words such as "chingari") → safety steps. A rule.
2. Booking, cancelling, refunds, prices, contacting a professional → says it can't, and why. A rule.
3. Otherwise Gemini picks one of 4 tools. If Gemini fails, a TF-IDF + logistic-regression model trained on 104
   example questions picks instead (the 4-tool rows of `helper/model/intents.csv`; its safety and scope rows are
   left to the rules).
4. If the model isn't sure, the app asks the customer which they meant.

**Eval results** (`helper/eval/report*.json`, all run 29 Nov 2026; 20 questions per set):

| Test set | Right tool: Gemini | Right tool: backup | Safety caught | Pushed to a pro when not needed |
|---|---|---|---|---|
| Used while building (50) | n/a | 50/50 | 4/4 | 0/16 |
| Held out, run once | 20/20 | 19/20 | 2/2 | 0/7 |
| Hinglish, blind (before the fix) | 13/20 | 13/20 | 0/2 | 1/7 |
| Hinglish, after the rule fix | 19/20 | 18/20 | 2/2 | 1/7 |

Care-list checks where the honest answer is "nothing to book": 7/7 passed. Gemini's average time to pick a tool:
1.2–2.0 seconds across the runs.

**What the checks changed**
- The blind Hinglish run missed both Hinglish safety cases ("chingari", "sss ki awaaz") and Hinglish booking and
  price requests. Hinglish words were added to the safety and scope rules only. 8 new phrasings written before the fix
  ran: 8/8 right.
- The held-out question "my AC trips the power when it starts" was read as a smell problem. Tripping words now point to
  "MCB keeps tripping", and the smell problem needs a smell word. 7 new phrasings: 6/7 right (missed: "geyser on karte
  hi light chali jaati hai").
- Still open, left as found: in Hinglish, cold water is read as a leak and a blocked drain as shaking.

**Honesty rules in the care list** (`helper/core/care.py`): nothing is marked due without a reason from the
customer's answers or the season; an unknown date says "Not sure" and lists signs to check; pest control appears only
if pests were seen; jobs usually done by the landlord or society point there. Every interval cites a public source.

## 4. Limits

- I wrote both My Home test sets myself, so the scores are first checks, not proof.
- 20 golden posts and 8 surveyed Urban Company customers are small samples: read the results as directional.
- No user tests with real customers yet; questions from user tests will be added to the held-out set.
- The prototypes are course work and are not linked to Urban Company.

## 5. Where to check each claim

| Claim | File |
|---|---|
| Collection and filter counts | `data/records.csv` (`status` column), `data/run_log.json` |
| Labels and gate results | `data/coded.csv` (`gate_status`) |
| Golden set | `data/golden_set.csv`, `data/golden_labels.csv` |
| Every dashboard number | `engine/analysis.py` |
| My Home evals | `helper/eval/report.json`, `helper/eval/report_gemini*.json`, `helper/eval/report_hinglish_blind.json` |
| Dropped first idea (Make it right) | `mvp/README.md` |
