"""Score the AI on the golden set (20 posts, checked and agreed by me) for My Home: one row per post.

The labels are in data/golden_labels.csv (drafted by Claude from the codebook, then checked and agreed by me post by
post); the AI answers are Gemini's labels for the same posts with the engine's labelling prompt, engine/label.py
(data/golden_rerun.csv). Each row
counts how many of my answers for that post the AI matched; expected/got is the post's scope (relevant or not, and who
is speaking). Scoring and the English text of the four posts not written in English come from engine/analysis.py, so
the discovery dashboard shows the same numbers for this run. Run from the repo root:
    python my_home/eval/build_golden_set.py
Writes my_home/eval/golden_set.csv, which the app's "Golden set results" reads.
"""
from __future__ import annotations

import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from engine import analysis as A  # noqa: E402

OUT = os.path.join(ROOT, "my_home", "eval", "golden_set.csv")


# What My Home shows: Gemini's labels for the 20 golden posts with the engine's labelling prompt
# (data/golden_rerun.csv). The discovery dashboard shows the same result; the evidence log also scores the n8n labels.
RUN = {"labels": "data/golden_rerun.csv", "model": "gemini-3.6-flash"}


def build() -> pd.DataFrame:
    records, _, run_info, _, golden = A.load()
    labels = pd.read_csv(os.path.join(ROOT, RUN["labels"]), dtype=str, keep_default_na=False)
    posts = A.prepare(labels, records, run_info.get("corrections"))
    rows = A.golden_posts(golden, posts).drop(columns=["differs"])
    return rows.assign(model=RUN["model"])


if __name__ == "__main__":
    out = build()
    out.to_csv(OUT, index=False)
    print(f"{int(out['pass'].sum())} of {len(out)} relevance and speaker right, {int(out['right_behaviour'].sum())} nothing made up, "
          f"{int(out['all_checks'].sum())} every answer right -> {OUT}")
