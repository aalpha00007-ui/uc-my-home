# My Home

A customer-side helper for Urban Company customers, built as a course prototype. Live: https://uc-my-home.streamlit.app

## The problem

Most customers' jobs go fine, yet many don't book again within 90 days. Nothing links a good job to the next
need. People don't know when things are due, don't know what else Urban Company does, and when something breaks
they turn to whoever is at hand. Evidence: the [discovery engine](https://uc-discovery.streamlit.app)
and a screener survey (8 Urban Company customers).

## What it does

1. **Just done.** The job and city. In the Urban Company app these would come from the booking, so the customer types
   nothing; in the prototype they are two drop-downs.
2. **What's in your home?** One tap per appliance (AC, water purifier, geyser, chimney, sofa, washing machine). No
   dates are asked: anything the customer hasn't told us shows as *Not sure*.
3. **Your next 3.** The three things the home needs next, each marked *Due now*, *Due in the next 90 days* or *Not
   sure*, with the reason and a public source. Each card asks only the question that changes its own date (when it
   was last done, hard water on the geyser, pets or kids on the sofa) as one-tap chips. *Remind me* offers the
   customer's own calendar (Google Calendar, or a file for Apple and Outlook); *Not needed* hides the card.
   Everything else sits in one section below.
4. **Your own rhythm.** The deep-clean card asks "How often do you like one?" with fixed choices (every 2, 3, 4 or 6
   months, or only when it's needed) and a *Custom* option where the customer picks any number of months from 1 to 24.

The earlier version asked about 22 questions before showing anything. This one reaches a list in about 4 or 5 taps.
The free-text "ask about anything at home" box was removed from the app on 10 Dec 2026; its code
(`core/router.py`, `core/tools.py`, `core/problems.py`) and tests stay in the repo.

## What it never does

It never books, messages Urban Company or professionals, or acts on an account. It shows no prices or offers and
doesn't scrape Urban Company (service names were read by hand from the public website on 29 Nov 2026). It doesn't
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

## How AI was used

AI labels and routes; code counts and decides. Gemini labelled the public posts behind the discovery engine, with
code gates on every label. An ask box that used Gemini to pick an answer was built, tested and then removed. The
care list itself is plain rules on purpose: every date must trace back to the customer's answers and a public source.
The full record is in [AI_EVIDENCE_LOG.md](../AI_EVIDENCE_LOG.md).

## User testing

The *Behind the prototype* tab keeps test notes for the session: when the list was shown and how long that took,
each card question answered, *Remind me* taps and calendar downloads, cards marked not needed (and undone), and
rhythm choices. Notes stay in the tester's browser, so ask each tester to click *Download test notes (.csv)* before
closing the tab.

## Checks

```
python -m pytest -q tests      # 40 tests
python eval/run_eval.py        # care-list checks, plus the removed ask box's routing evals; writes eval/report.json
```

Care-list checks where the honest answer is "nothing to book" or "not sure": 9/9 passed (`eval/report.json`).

Evals of the removed ask box (code still in the repo):

| Test set | Right tool | Safety caught | Right problem | Pushed to a pro when not needed |
|---|---|---|---|---|
| Used while building (50 messages) | 50/50 | 4/4 | 24/24 | 0/16 |
| Held out, run once (20 messages) | 19/20 | 2/2 | 9/10 | 0/7 |

The held-out problem score is 10/10 now, but one of those questions shaped a fix, so 9/10 is the blind score. The
full record, including the Gemini runs, is in [AI_EVIDENCE_LOG.md](../AI_EVIDENCE_LOG.md). I wrote both test sets
myself, so treat these scores as a first check.

## Keeping the live apps awake

Free Streamlit apps go to sleep after about 12 hours without a visitor. `.github/workflows/keep-awake.yml` opens
this app and the discovery dashboard in a real browser every 6 hours and clicks the wake-up button if one shows.
It can also be run by hand from the repo's Actions tab.

## Run it

```
pip install -r helper/requirements.txt
streamlit run helper/app.py
```
