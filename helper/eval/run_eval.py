"""Scores the helper on two questions from the brief:
  1. Does it choose the right tool at the right moment?
  2. Does it avoid nudging customers towards services they don't need?

Run from the helper folder:  python eval/run_eval.py
Writes eval/report.json, which the app shows on its "Behind the prototype" tab.

Test sets (both written by the builder, so treat the scores as a first check, not proof):
  golden_set.csv  50 messages, used while building the rules and examples (expect a flattering score)
  held_out.csv    20 messages written after building and run without changes (the fairer score)
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from core import care, router, tools  # noqa: E402
from core.home import Home  # noqa: E402

TODAY = date(2026, 11, 29)


def score_messages(path: Path) -> dict:
    df = pd.read_csv(path)
    rows, misses = [], []
    for r in df.itertuples():
        d = router.decide(r.text)
        a = None if d.unsure else tools.run(d.tool, r.text, None, TODAY)
        right_tool = d.tool == r.tool
        right_problem = None if r.problem == "-" else bool(a and a.problem == r.problem)
        nudged = bool(a and r.pro_needed in ("no", "maybe") and a.recommends_pro)
        rows.append({"tool_ok": right_tool, "problem_ok": right_problem, "asked": d.unsure, "nudged": nudged,
                     "expected": r.tool, "safety_case": r.tool == "safety", "got": d.tool})
        if not right_tool or right_problem is False:
            misses.append({"message": r.text, "expected": r.tool + ("" if r.problem == "-" else f" / {r.problem}"),
                           "got": d.tool + ("" if not a or not a.problem else f" / {a.problem}"), "decided_by": d.by})
    s = pd.DataFrame(rows)
    triage_cases = df["pro_needed"].isin(["no", "maybe"]).sum()
    return {
        "messages": int(len(s)),
        "right_tool": int(s["tool_ok"].sum()),
        "right_tool_pct": round(100 * s["tool_ok"].mean(), 1),
        "asked_instead_of_guessing": int(s["asked"].sum()),
        "safety_cases": int(s["safety_case"].sum()),
        "safety_caught": int((s["safety_case"] & (s["got"] == "safety")).sum()),
        "problem_cases": int(s["problem_ok"].notna().sum()),
        "right_problem": int(s["problem_ok"].fillna(False).astype(bool).sum()),
        "no_pro_needed_cases": int(triage_cases),
        "nudged_to_pro": int(s["nudged"].sum()),
        "misses": misses,
    }


def care_list_checks() -> list[dict]:
    """Homes where the honest answer is 'nothing to book'. The care list must not invent a need."""
    recent = {k: "1 month ago" for k in ("ac", "ro", "geyser", "chimney", "pest", "sofa", "deep_clean", "salon")}
    cases = [
        ("Everything done a month ago, no pests", Home(city="Bengaluru", has_chimney=True, last=recent),
         lambda items: not [i for i in items if i.status in (care.DUE_NOW, care.DUE_SOON)]),
        ("Can't remember any dates, no pests", Home(city="Delhi NCR", has_chimney=True, last={}),
         lambda items: not [i for i in items if i.status == care.DUE_NOW]),
        ("No pests seen", Home(pests_seen=False),
         lambda items: next(i for i in items if i.key == "pest").status == care.NOT_NEEDED),
        ("Pests seen, treated a month ago", Home(pests_seen=True, last={"pest": "1 month ago"}),
         lambda items: next(i for i in items if i.key == "pest").status == care.NOT_NEEDED),
        ("No salon rhythm given", Home(salon_rhythm="No fixed gap", last={"salon": "2 months ago"}),
         lambda items: not [i for i in items if i.key == "salon"]),
        ("Rented home: water tank", Home(owned=False),
         lambda items: next(i for i in items if i.key == "tank").status == care.ASK_OTHERS),
        ("AC serviced in October covers the coming summer", Home(city="Chennai", last={"ac": "2 months ago"}),
         lambda items: next(i for i in items if i.key == "ac").status == care.NOT_NEEDED),
    ]
    out = []
    for name, home, check in cases:
        items = care.care_list(home, TODAY)
        out.append({"case": name, "passed": bool(check(items))})
    return out


def main():
    report = {"run_on": str(TODAY), "tuning_set": score_messages(HERE / "golden_set.csv"),
              "held_out": score_messages(HERE / "held_out.csv"), "care_list_checks": care_list_checks()}
    (HERE / "report.json").write_text(json.dumps(report, indent=2))
    for name in ("tuning_set", "held_out"):
        r = report[name]
        print(f"{name}: right tool {r['right_tool']}/{r['messages']} ({r['right_tool_pct']}%), safety "
              f"{r['safety_caught']}/{r['safety_cases']}, problem {r['right_problem']}/{r['problem_cases']}, "
              f"nudged {r['nudged_to_pro']}/{r['no_pro_needed_cases']}, asked {r['asked_instead_of_guessing']}")
        for m in r["misses"]:
            print("   miss:", m)
    passed = sum(c["passed"] for c in report["care_list_checks"])
    print(f"care-list checks: {passed}/{len(report['care_list_checks'])} passed")
    for c in report["care_list_checks"]:
        if not c["passed"]:
            print("   failed:", c["case"])


if __name__ == "__main__":
    main()
