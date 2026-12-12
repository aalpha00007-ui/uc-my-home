"""Compare the engine prompt's labels for all 892 posts (data/engine_prompt_full_run.csv) with the labels behind every
count (data/coded.csv, from the n8n workflow). Run from the repo root:  python scripts/check_full_run.py

It prints the golden-set score of both, and how often the full run fills in an answer the post doesn't give:
posts it says went back to Urban Company, or needed routine upkeep, where the n8n label is "Not stated", and how many
of those posts use any words about booking again or about a schedule (a plain text search, deliberately generous).
"""
import os
import re
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from engine import analysis as A  # noqa: E402

AGAIN = re.compile(r"\b(again|rebook|re-book|next time|every time|always (use|book)|regular(ly)?|keep using|will book|"
                   r"book(ed)? (it )?(once )?again|second time|repeat)\b", re.I)
SCHEDULE = re.compile(r"\b(due|every (month|year|\d+ months)|annual|yearly|regular|routine|service(d)? after|time for)\b",
                      re.I)

records, coded, log, _, golden = A.load()
full = pd.read_csv("data/engine_prompt_full_run.csv", dtype=str, keep_default_na=False)
for name, labels in (("n8n labels (data/coded.csv)", coded), ("engine prompt, all 892 posts", full)):
    s = A.golden_summary(A.golden_cases(golden, A.prepare(labels, records, log.get("corrections"))))
    print(f"{name}: relevance and speaker right {s['cases_passed']}/20, nothing made up {s['right_behaviour']}/20, "
          f"all checks {s['all_checks']}/20, answers {s['agree']}/{s['answers']}")
text = records.set_index("record_id")["text"]
old, new = coded.set_index("record_id"), full.set_index("record_id")
for field, value, words in (("turn_to_next", "Urban Company again", AGAIN),
                            ("need_trigger", "Routine upkeep or service due", SCHEDULE)):
    added = [r for r in new.index if new.loc[r, field] == value and old.loc[r, field] == "Not stated"]
    hits = sum(bool(words.search(text[r])) for r in added)
    print(f"{field} = {value!r} where the n8n label says Not stated: {len(added)} posts; {hits} use any such words")
