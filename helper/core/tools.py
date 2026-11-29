"""The helper's tools. Each one answers from the customer's answers, the care rules and public guidance.

Every answer says what it is based on. None of them books, contacts anyone or shows prices.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from . import care, coverage, problems
from .home import Home, nice

CARE_WORDS = {
    "ac": r"\b(ac|a\.c|air ?con\w*|aircon)\b", "ro": r"\bro\b|purifier|water filter|membrane",
    "geyser": r"geyser|water heater", "chimney": r"chimney", "pest": r"pest|cockroach|roach|termite|bed ?bug|keed",
    "sofa": r"sofa|couch|mattress|carpet", "salon": r"salon|haircut|hair cut|facial|wax|manicure|pedicure",
    "deep_clean": r"deep clean|bathroom|kitchen clean|cleaning|safai", "washer": r"washing machine|washer",
    "electric": r"electric\w*|wiring|switch", "plumbing": r"plumb\w*|tap|pipe|drain|flush",
}


@dataclass
class Answer:
    tool: str
    title: str
    lines: list = field(default_factory=list)       # markdown lines, shown in order
    based_on: str = ""
    recommends_pro: bool = False                     # True only when we say a professional is needed now
    safety: bool = False
    problem: str | None = None
    care_key: str | None = None
    follow_up: list = field(default_factory=list)    # suggested next questions


def lc_first(s: str) -> str:
    """Lower-case the first letter for use mid-sentence, but keep words like AC, RO and MCB."""
    first = s.split(" ", 1)[0]
    return s if first.isupper() and len(first) > 1 else s[:1].lower() + s[1:]


def care_key(text: str) -> str | None:
    t = text.lower()
    for key, pattern in CARE_WORDS.items():
        if re.search(pattern, t):
            return key
    return None


def triage(text: str, home: Home | None = None) -> Answer:
    from .router import SAFETY
    found = problems.match(text, 4)
    if not SAFETY.search(text):          # a safety problem needs safety words, not just a similar sentence
        found = [f for f in found if not problems.BY_KEY[f[0]].safety]
    (best, score), *rest = found
    if score < problems.MIN_MATCH:
        return Answer("triage", "I couldn't tell what's wrong yet",
                      ["Tell me **what** is affected and **what it's doing**, for example: *'AC is on but the air "
                       "isn't cold'* or *'bathroom tap drips when closed'*."], based_on="no close match")
    p = problems.BY_KEY[best]
    if p.safety:
        return safety(text)
    head = {"no": "You probably don't need anyone. Try this first",
            "maybe": "Try these first, and call someone only if they don't work",
            "yes": "This needs a professional, but try this while you wait"}[p.need]
    lines = [f"**{head}.**", "**Try first (safe, 5 minutes):**"] + [f"{i}. {s}" for i, s in enumerate(p.try_first, 1)]
    if p.call_if:
        lines += ["**Call a professional if:** " + "; ".join(lc_first(c) for c in p.call_if) + "."]
    section = coverage.COVERAGE.get(p.cover, ("", ""))[0]
    who = f"**Who to call:** {p.pro}"
    if section:
        who += f". On Urban Company, look under *{section}*."
    if home is not None and not home.owned and p.key in {"seepage"}:
        who += " In a rented home, ask your landlord first."
    lines.append(who)
    if p.red_flags:
        lines.append("**Don't pay for:** " + "; ".join(lc_first(f) for f in p.red_flags) + ".")
    follow = [f"What should a good {lc_first(care.TITLES.get(p.care, p.pro))} include?"] if p.care else []
    if rest and rest[0][1] >= problems.MIN_MATCH and rest[0][1] > score - 0.05:
        other = problems.BY_KEY[rest[0][0]]
        lines.append(f"*Not quite it? It may also be: {lc_first(other.title)}.*")
    return Answer("triage", p.title, lines, based_on=f"closest of {len(problems.PROBLEMS)} common problems",
                  recommends_pro=p.need == "yes", problem=p.key, care_key=p.care, follow_up=follow)


def due(text: str, home: Home | None, today: date) -> Answer:
    key = care_key(text)
    if home is None:
        return Answer("due", "Fill in your home first", ["Your dates depend on your city, your appliances and when "
                      "things were last done. Fill in **① Your home** above and ask again."], based_on="no home yet")
    items = care.care_list(home, today)
    match = [i for i in items if i.key == key or i.key.startswith(f"{key}_")] if key else []
    if not match:
        c = care.counts(items)
        lines = [f"- **{s}:** {', '.join(i.title for i in items if i.status == s)}" for s in
                 (care.DUE_NOW, care.DUE_SOON, care.NOT_SURE) if c[s]]
        if not lines:
            lines = ["Nothing is due in the next 90 days."]
        return Answer("due", "What's coming up at home", lines + ["See **② Your next 90 days** for the reasons."],
                      based_on="your care list")
    lines = []
    for i in match:
        when = f" ({nice(i.due)})" if i.due and i.status in (care.DUE_NOW, care.DUE_SOON, care.LATER) else ""
        lines.append(f"**{i.title}: {i.status}{when}.** {i.why}")
        if i.signs:
            lines.append("Signs to check: " + "; ".join(lc_first(s) for s in i.signs) + ".")
    first = match[0]
    return Answer("due", f"{first.title}: {lc_first(first.status)}", lines, based_on=first.source[0] or "your answers",
                  recommends_pro=first.status == care.DUE_NOW and first.who == "A professional",
                  care_key=first.checklist_key)


def checklist(text: str) -> Answer:
    key = care_key(text)
    if key is None:
        (best, score), = problems.match(text, 1)
        key = problems.BY_KEY[best].care if score >= problems.MIN_MATCH else None
    if key not in care.CHECKLIST:
        return Answer("checklist", "Which job do you mean?", ["Tell me the job, for example *'AC service'*, *'RO "
                      "service'* or *'bathroom deep clean'*, and I'll list what a good one includes."])
    lines = [f"- {c}" for c in care.CHECKLIST[key]]
    t = text.lower()
    if key == "ac" and re.search(r"gas|refill", t):
        lines.insert(0, "**About a gas refill:** it's only needed if there's a leak. Ask for the pressure reading "
                        "and a leak check first; a properly sealed AC doesn't use up gas.")
    if key == "ro" and re.search(r"membrane|all filters|filter", t):
        lines.insert(0, "**About changing filters:** ask for the TDS of your tap and purified water. If purified-water "
                        "TDS is normal and flow is fine, the membrane usually doesn't need changing yet.")
    title = {"ac": "AC service", "ro": "Water purifier service"}.get(key, care.TITLES.get(key, key.replace('_', ' ')))
    src = care.SOURCES.get("ac_check" if key == "ac" else key, ("", ""))[0]
    return Answer("checklist", f"A good {lc_first(title)} includes", lines + ["*Tick these off before the professional "
                  "leaves; it's fine to ask.*"], based_on=src or "common good practice", care_key=key)


def where(text: str) -> Answer:
    key, section = coverage.find(text)
    if key is None:
        return Answer("coverage", "Which service do you mean?", ["Name the job, for example *'water tank cleaning'* or "
                      "*'carpenter'*."])
    if section is None:
        return Answer("coverage", "I couldn't find this on Urban Company",
                      [f"I didn't see it on Urban Company's public service pages (checked {coverage.CHECKED}). "
                       "Search in the app to be sure, or ask your society, landlord or a local provider."],
                      based_on="Urban Company's public website")
    return Answer("coverage", "Yes, Urban Company lists this", [f"Look under **{section}** in the Urban Company app.",
                  "Names can differ a little by city. This helper can't book it for you."],
                  based_on=f"Urban Company's public website, checked {coverage.CHECKED}")


def safety(text: str) -> Answer:
    t = text.lower()
    gas = bool(re.search(r"gas|lpg|cylinder|hiss", t))
    p = problems.BY_KEY["gas_smell" if gas else "sparks"]
    lines = ["**Do this now:**"] + [f"{i}. {s}" for i, s in enumerate(p.try_first, 1)]
    lines.append("This is not something to book online and wait for. Once it's safe, " +
                 ("the gas agency will check the cylinder and pipe." if gas else
                  "an electrician should check the wiring before you use it again."))
    return Answer("safety", "Stop: make it safe first", lines, based_on="safety rule", safety=True, problem=p.key)


def out_of_scope(text: str) -> Answer:
    t = text.lower()
    if re.search(r"price|cost|charges?|kitna|how much|discount|coupon|promo|cheaper", t):
        msg = "I don't show prices or offers. You'll see the current price in the Urban Company app before you book."
    else:
        msg = ("I can't book, cancel, reschedule, refund or contact anyone for you. Do that in the Urban Company "
               "app. I can help you decide *whether* you need it and *what a good job looks like*.")
    return Answer("out_of_scope", "That's something I don't do", [msg], based_on="scope rule")


def run(tool: str, text: str, home: Home | None, today: date) -> Answer:
    if tool == "triage":
        return triage(text, home)
    if tool == "due":
        return due(text, home, today)
    if tool == "checklist":
        return checklist(text)
    if tool == "coverage":
        return where(text)
    if tool == "safety":
        return safety(text)
    return out_of_scope(text)
