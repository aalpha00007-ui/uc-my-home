"""Scores the helper on two questions from the brief:
  1. Does it choose the right tool at the right moment?
  2. Does it avoid nudging customers towards services they don't need?

Run from the helper folder:  python eval/run_eval.py
Writes eval/report.json, which the app shows on its "Behind the prototype" tab.

With a key:  GEMINI_API_KEY=... python eval/run_eval.py --gemini
Runs the held-out set through Gemini instead of the trained model and writes eval/report_gemini.json.
The app's Behind tab can run the same comparison live.

Test sets (both written by the builder, so treat the scores as a first check, not proof):
  golden_set.csv  50 messages, used while building the rules and examples (expect a flattering score)
  held_out.csv    20 messages written after building and run without changes (the fairer score)
  after_fix.csv   7 new phrasings written after the problem-matcher fix of 29 Nov, to check the fix wasn't fitted
                  to the one held-out question it fixed
  hinglish.csv    20 Hinglish questions, written and labelled before any run (blind result in report_hinglish_blind.json)
  hinglish_after_fix.csv  8 Hinglish phrasings written before the safety and scope rule fix was run
"""
from __future__ import annotations

import json
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from core import care, problems, router, tools  # noqa: E402
from core.home import Home  # noqa: E402

TODAY = date(2026, 11, 29)

# Changes made after looking at held-out results. Each one means a held-out question is no longer a blind test.
NOTES = [
    "29 Nov 2026: after the held-out run, the problem matcher was changed so tripping words (trip, MCB, power goes "
    "off) point to 'MCB keeps tripping' and the musty-smell problem needs a smell word. This fixed the held-out miss "
    "'my AC trips the power when it starts', so that question is no longer a blind test: before the fix the "
    "held-out problem score was 9/10.",
    "29 Nov 2026: the blind Hinglish run (trained backup) found the safety rule missed Hinglish ('chingari', 'sss ki "
    "awaaz') and the scope rule missed Hinglish booking, price and contact requests: right tool 13/20, safety 0/2. "
    "Hinglish words were added to both rules (no other change); 8 phrasings written before re-running all pass.",
]


def after_fix_check() -> dict:
    """New phrasings written after the fix: does it work beyond the question it was made for?"""
    df = pd.read_csv(HERE / "after_fix.csv")
    misses = []
    for r in df.itertuples():
        got = problems.match(r.text, 1)[0][0]
        if got != r.problem:
            misses.append({"message": r.text, "expected": r.problem, "got": got})
    return {"cases": int(len(df)), "right_problem": int(len(df) - len(misses)), "misses": misses}


def score_messages(path: Path, llm=None, pause: float = 0.0, on_progress=None) -> dict:
    """Score one test set. With llm (a Gemini client) the router asks Gemini; otherwise the trained model.
    Safety and scope rules run first either way."""
    df = pd.read_csv(path)
    rows, misses, seconds, models = [], [], [], {}
    for i, r in enumerate(df.itertuples()):
        t0 = time.monotonic()
        d = router.decide(r.text, llm)
        if d.by.startswith("Gemini"):
            seconds.append(time.monotonic() - t0)
            models[llm.last_model] = models.get(llm.last_model, 0) + 1
        a = None if d.unsure else tools.run(d.tool, r.text, None, TODAY)
        right_tool = d.tool == r.tool
        right_problem = None if r.problem == "-" else bool(a and a.problem == r.problem)
        nudged = bool(a and r.pro_needed in ("no", "maybe") and a.recommends_pro)
        rows.append({"tool_ok": right_tool, "problem_ok": right_problem, "asked": d.unsure, "nudged": nudged,
                     "expected": r.tool, "safety_case": r.tool == "safety", "got": d.tool,
                     "by_rule": d.by.endswith("rule"), "by_gemini": d.by.startswith("Gemini"),
                     "fell_back": "Gemini didn't answer" in d.by})
        if not right_tool or right_problem is False:
            misses.append({"message": r.text, "expected": r.tool + ("" if r.problem == "-" else f" / {r.problem}"),
                           "got": d.tool + ("" if not a or not a.problem else f" / {a.problem}"), "decided_by": d.by})
        if on_progress:
            on_progress(i + 1, len(df))
        if llm is not None and pause and not d.by.endswith("rule") and i + 1 < len(df):
            time.sleep(pause)   # stay under the free tier's requests-per-minute limit
    s = pd.DataFrame(rows)
    triage_cases = df["pro_needed"].isin(["no", "maybe"]).sum()
    out = {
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
    if llm is not None:
        out.update({
            "decided_by_rules": int(s["by_rule"].sum()),
            "decided_by_gemini": int(s["by_gemini"].sum()),
            "fell_back_to_trained_model": int(s["fell_back"].sum()),
            "gemini_models": models,
            "gemini_avg_seconds": round(sum(seconds) / len(seconds), 2) if seconds else None,
        })
    return out


SETS = {"held_out": "Held-out (20, English)", "hinglish": "Hinglish (20)"}


def gemini_report(llm, pause: float = 4.0, on_progress=None, test_set: str = "held_out") -> dict:
    """A test set through Gemini, next to the trained model's score on the same set."""
    path = HERE / f"{test_set}.csv"
    return {"run_on": str(date.today()), "test_set": test_set,
            f"{test_set}_gemini": score_messages(path, llm, pause, on_progress),
            f"{test_set}_trained_model": score_messages(path)}


def care_list_checks() -> list[dict]:
    """Homes where the honest answer is 'nothing to book'. The care list must not invent a need."""
    recent = {k: "1 month ago" for k in ("ac", "ro", "geyser", "chimney", "pest", "sofa", "deep_clean", "salon")}
    cases = [
        ("Everything done a month ago, no pests", Home(city="Bengaluru", has_chimney=True, last=recent),
         lambda items: not [i for i in items if i.status in (care.DUE_NOW, care.DUE_SOON)]),
        ("Can't remember any dates, no pests", Home(city="Delhi NCR", has_chimney=True, last={}),
         lambda items: not [i for i in items if i.status in (care.DUE_NOW, care.DUE_SOON)]),
        ("No dates, inside the AC summer window (10 Feb): AC is Not sure, not Due", Home(city="Bengaluru", last={}),
         lambda items: next(i for i in items if i.key == "ac").status == care.NOT_SURE, date(2027, 2, 10)),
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
        ("Pest control just done, pests question not answered", Home(pests_seen=None, last={"pest": "This month"}),
         lambda items: next(i for i in items if i.key == "pest").status == care.NOT_NEEDED),
    ]
    out = []
    for name, home, check, *when in cases:
        items = care.care_list(home, when[0] if when else TODAY)
        out.append({"case": name, "passed": bool(check(items))})
    return out


def main():
    if "--gemini" in sys.argv:
        from core.llm import Gemini
        g = Gemini()
        if not g.available:
            sys.exit("Set GEMINI_API_KEY first.")
        test_set = "hinglish" if "--hinglish" in sys.argv else "held_out"
        rep = gemini_report(g, on_progress=lambda i, n: print(f"  {i}/{n}", end="\r"), test_set=test_set)
        name = "report_gemini.json" if test_set == "held_out" else f"report_gemini_{test_set}.json"
        (HERE / name).write_text(json.dumps(rep, indent=2))
        print(json.dumps({k: v for k, v in rep[f"{test_set}_gemini"].items() if k != "misses"}, indent=2))
        return
    report = {"run_on": str(TODAY), "tuning_set": score_messages(HERE / "golden_set.csv"),
              "held_out": score_messages(HERE / "held_out.csv"), "care_list_checks": care_list_checks(),
              "after_fix_check": after_fix_check(), "notes": NOTES,
              "hinglish": score_messages(HERE / "hinglish.csv"),
              "hinglish_after_fix": score_messages(HERE / "hinglish_after_fix.csv")}
    (HERE / "report.json").write_text(json.dumps(report, indent=2))
    for name in ("tuning_set", "held_out", "hinglish", "hinglish_after_fix"):
        r = report[name]
        print(f"{name}: right tool {r['right_tool']}/{r['messages']} ({r['right_tool_pct']}%), safety "
              f"{r['safety_caught']}/{r['safety_cases']}, problem {r['right_problem']}/{r['problem_cases']}, "
              f"nudged {r['nudged_to_pro']}/{r['no_pro_needed_cases']}, asked {r['asked_instead_of_guessing']}")
        for m in r["misses"]:
            print("   miss:", m)
    a = report["after_fix_check"]
    print(f"after-fix phrasings: right problem {a['right_problem']}/{a['cases']}")
    for m in a["misses"]:
        print("   miss:", m)
    passed = sum(c["passed"] for c in report["care_list_checks"])
    print(f"care-list checks: {passed}/{len(report['care_list_checks'])} passed")
    for c in report["care_list_checks"]:
        if not c["passed"]:
            print("   failed:", c["case"])


if __name__ == "__main__":
    main()
