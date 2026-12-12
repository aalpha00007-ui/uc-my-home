"""Care-list checks: homes where the honest answer is 'nothing to book' or 'not sure'. The care list must not invent a
need. Run from the my_home folder:

    python eval/run_care_checks.py        # -> eval/report_care.json, shown on the app's "How it works and how it's checked" tab

The reference date is fixed (AS_OF), so every run gives the same answer.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from core import care  # noqa: E402
from core.home import Home  # noqa: E402

AS_OF = date(2026, 11, 29)


def checks() -> list[dict]:
    recent = {k: "1 month ago" for k in ("ac", "ro", "geyser", "chimney", "pest", "sofa", "deep_clean", "salon")}
    due = (care.DUE_NOW, care.DUE_SOON)
    cases = [
        ("Everything done a month ago, no pests", Home(city="Bengaluru", has_chimney=True, last=recent),
         lambda items: not [i for i in items if i.status in due]),
        ("Can't remember any dates, no pests", Home(city="Delhi NCR", has_chimney=True, last={}),
         lambda items: not [i for i in items if i.status in due]),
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
        out.append({"case": name, "passed": bool(check(care.care_list(home, when[0] if when else AS_OF)))})
    return out


def main():
    report = {"dates_as_of": str(AS_OF), "care_list_checks": checks()}
    (HERE / "report_care.json").write_text(json.dumps(report, indent=2))
    results = report["care_list_checks"]
    print(f"care-list checks: {sum(c['passed'] for c in results)}/{len(results)} passed")
    for c in results:
        if not c["passed"]:
            print("   failed:", c["case"])


if __name__ == "__main__":
    main()
