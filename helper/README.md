# My Home

A customer-side helper for Urban Company customers, built as a course prototype. Live: https://uc-my-home.streamlit.app

## The problem

Most customers' jobs go fine, yet many don't book again within 90 days. Nothing links a good job to the next
need. People don't know when things are due, don't know what else Urban Company does, and when something breaks
they turn to whoever is at hand. Evidence: the [discovery engine](https://uc-discovery.streamlit.app)
and a screener survey (8 Urban Company customers).

## What it does

1. **Your home.** City, rented or owned, appliances, and roughly when each job was last done.
2. **Your next 90 days.** Every item is marked *Due now*, *Due in the next 90 days*, *Not sure*, *Later*, *Not needed*
   or a habit to do yourself, with the reason and a public source.
3. **Ask about anything at home.** Something broken, a date, what a good job includes, or whether Urban Company offers
   it. In English or Hinglish.
4. **Save your reminders.** A calendar file (.ics) the customer adds to their own calendar.

## What it never does

It never books, messages Urban Company or professionals, or acts on an account. It shows no prices or offers and
doesn't scrape Urban Company (service names were read by hand from the public website on 29 Nov 2026). It doesn't
push services people don't need:

- If the customer can't remember when something was done, the item says **Not sure** and lists signs to check.
- Pest control appears only if the customer has seen pests.
- Salon and deep-clean dates follow the customer's own rhythm.
- Water-tank cleaning in a rented home points to the landlord or society.

## How it chooses a tool

1. Safety words (gas, sparks, shock, smoke) → safety steps. A rule, never a model.
2. Booking, cancelling, refunds, prices, contacting a professional → says it can't, and why. A rule.
3. Otherwise a small text model (TF-IDF + logistic regression, trained on `model/intents.csv` when the app starts)
   picks *triage*, *due*, *checklist* or *coverage*. Cue words such as "how often" or "does Urban Company" nudge
   its scores. If `GEMINI_API_KEY` is set, Gemini picks instead, behind the same two rules.
4. If the model isn't sure, the app asks the customer which they meant.

A second model matches the customer's words against 24 common problems (`core/problems.py`).

## Checks

```
python -m pytest -q tests      # 24 tests
python eval/run_eval.py        # tool choice, safety, nudging; writes eval/report.json
```

| Test set | Right tool | Safety caught | Right problem | Pushed to a pro when not needed |
|---|---|---|---|---|
| Used while building (50 messages) | 50/50 | 4/4 | 24/24 | 0/16 |
| Held out, run once (20 messages) | 19/20 | 2/2 | 9/10 | 0/7 |

Care-list checks where the honest answer is "nothing to book": 7/7 passed. The full record, including the Gemini runs, is in [AI_EVIDENCE_LOG.md](../AI_EVIDENCE_LOG.md). I wrote both test sets myself, so treat
these scores as a first check. Real questions from user tests are added to the held-out set after each round.

## Run it

```
pip install -r helper/requirements.txt
streamlit run helper/app.py
```
