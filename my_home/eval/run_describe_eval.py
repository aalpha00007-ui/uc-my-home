"""Scores the 'Describe your home' reader.

    python eval/run_describe_eval.py            # tuning, held-out and messy sets -> eval/report_describe.json

The blind test of the held-out and messy sets is in eval/report_describe_blind.json. The current reader's scores on
the same sets (eval/report_describe.json) are not blind, because those sets were used to tune it.

For each description it compares the answers read with the answers a careful person would take from the words:
  right     an expected answer read correctly
  wrong     an answer read with a different value, or an answer the words don't give (both shown as misses)
  missed    an expected answer not read (the card then says Not sure and asks, so a miss costs a tap)
'Wrong dates' is the number that matters most: a wrong date could make something look due when it isn't.
The keyword baseline swaps the model for an exact list of the same training phrases, to show what the model adds.
"""
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from core import reader  # noqa: E402


class Keywords:
    """Exact phrase lookup with the same training phrases: what plain keyword rules would do."""
    def __init__(self):
        import pandas as pd
        df = pd.read_csv(reader.PHRASES)
        self.lookup = dict(zip(df["text"].str.lower(), df["label"]))
        self.classes_ = np.array(sorted(set(df["label"]) | {"none"}))

    def predict_proba(self, texts):
        out = np.zeros((len(texts), len(self.classes_)))
        for i, t in enumerate(texts):
            out[i, list(self.classes_).index(self.lookup.get(t, "none"))] = 1.0
        return out


def score(path: Path, clf=None) -> dict:
    data = json.loads(path.read_text())
    today = date.fromisoformat(data["today"])
    tot = {"descriptions": len(data["cases"]), "expected": 0, "right": 0, "wrong": 0, "extra": 0, "missed": 0,
           "dates_expected": 0, "dates_right": 0, "wrong_dates": 0, "all_right": 0}
    misses = []
    for case in data["cases"]:
        got = reader.read(case["text"], today, clf=clf).state()
        exp = case["expected"]
        tot["expected"] += len(exp)
        ok = True
        for k, v in exp.items():
            is_date = k.startswith("w_")
            tot["dates_expected"] += is_date
            if k not in got:
                tot["missed"] += 1
                ok = False
                misses.append({"text": case["text"], "field": k, "expected": v, "got": None})
            elif got[k] == v:
                tot["right"] += 1
                tot["dates_right"] += is_date
            else:
                tot["wrong"] += 1
                tot["wrong_dates"] += is_date
                ok = False
                misses.append({"text": case["text"], "field": k, "expected": v, "got": got[k]})
        for k, v in got.items():
            if k not in exp and k != "rhythm_months":
                tot["extra"] += 1
                tot["wrong_dates"] += k.startswith("w_")
                ok = False
                misses.append({"text": case["text"], "field": k, "expected": None, "got": v})
        tot["all_right"] += ok
    given = tot["right"] + tot["wrong"] + tot["extra"]
    tot["precision_pct"] = round(100 * tot["right"] / given, 1) if given else 0.0
    tot["recall_pct"] = round(100 * tot["right"] / tot["expected"], 1) if tot["expected"] else 0.0
    tot["misses"] = misses
    return tot


def main():
    report = {"model": "TF-IDF (words + letter groups) + logistic regression, trained "
              "in the app on model/home_phrases.csv and model/common_words.txt; no API key"}
    for name, file in (("tuning", "describe_tuning.json"), ("held_out", "describe_held_out.json"),
                       ("messy", "describe_messy.json")):
        if "--tuning-only" in sys.argv and name != "tuning":
            continue
        report[name] = score(HERE / file)
        report[f"{name}_keywords_only"] = score(HERE / file, Keywords())
    blind = HERE / "report_describe_blind.json"
    if blind.exists():
        report["blind"] = {k: {x: y for x, y in v.items() if x != "misses"} if isinstance(v, dict) else v
                           for k, v in json.loads(blind.read_text()).items()}
    if "--tuning-only" not in sys.argv:
        (HERE / "report_describe.json").write_text(json.dumps(report, indent=2))
    for name, r in report.items():
        if not isinstance(r, dict) or name == "blind":
            continue
        print(f"{name}: right {r['right']}/{r['expected']} (recall {r['recall_pct']}%, precision {r['precision_pct']}%), "
              f"wrong {r['wrong']}, extra {r['extra']}, missed {r['missed']}, wrong dates {r['wrong_dates']}, "
              f"descriptions fully right {r['all_right']}/{r['descriptions']}")
        if "keywords" not in name:
            for m in r["misses"]:
                print("   ", m["field"], "expected", m["expected"], "got", m["got"], "|", m["text"][:90])


if __name__ == "__main__":
    main()
