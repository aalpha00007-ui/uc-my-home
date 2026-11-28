"""'Ask anything about this booking': fixed answers built from this booking's facts, checked by code.

No API key: the question is routed by keywords (English and Hinglish) to one of a few intents, and the answer is
filled with numbers from the remedy plan. The same message gates run on every answer.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from core.cases import inr
from core.message import run_gates

INTENTS = [
    ("refund", r"refund|money back|paise wapas|paisa wapas|return.*money|kab milega|when.*(get|receive)"),
    ("fee", r"fee|charge|charged|penalt|cancellation"),
    ("redo", r"redo|again|free|dobara|fix it|come back|re-?do|repeat"),
    ("same_pro", r"same (pro|professional|person|guy|lady|technician)|wahi|different (pro|professional)|choose"),
    ("person", r"person|human|call|talk|agent|manager|baat|speak|support"),
    ("offer", r"discount|offer|coupon|cashback|next booking|credit"),
    ("damage", r"damage|broke|broken|stolen|missing|hurt|injur|unsafe|harass"),
]


@dataclass
class Reply:
    text: str
    intent: str
    mode: str = "fixed"
    checks: list = field(default_factory=list)


def route(question: str) -> str:
    q = question.lower()
    for name, pat in INTENTS:
        if re.search(pat, q):
            return name
    return "other"


def answer(question: str, p: dict, facts: dict) -> Reply:
    intent = route(question)
    r = p["route"]
    if intent == "refund":
        if r == "refund_diff":
            text = f"We're refunding {inr(p['diff'])}, the difference between the quote and the bill, to your original payment in 3 to 5 working days."
        elif r in ("fix", "rescue") and p["refund"]:
            text = f"If you pick the refund, {inr(p['refund'])} goes back to your original payment in 3 to 5 working days."
        elif r == "person":
            text = "Your case manager confirms any refund on the call, so you don't have to fill in a form."
        else:
            text = "Nothing went wrong with this booking, so there's no refund to process."
    elif intent == "fee":
        if r == "rescue":
            text = "You won't pay a cancellation fee. The professional cancelled, so it's waived automatically."
        elif r == "fix":
            text = "The redo is free. You won't pay a visit fee or anything else for it."
        else:
            text = "You won't be charged anything extra for sorting this out."
    elif intent == "redo":
        if r in ("fix", "credit"):
            text = "The redo is free, with a top-rated professional, in a slot within 48 hours. Pick a time under Your options."
        elif r == "rescue":
            text = "A replacement professional can come today. Pick one under Your options, or choose another day."
        else:
            text = "A person handles this case, so they'll arrange any redo with you on the call."
    elif intent == "same_pro":
        text = ("For a redo we suggest a different top-rated professional, but you can ask for the same one if you "
                "prefer. Tell the case manager or pick a slot that suits them.")
    elif intent == "person":
        text = "Tap Talk to a person. A case manager calls within 30 minutes, 8 AM to 10 PM, and stays with your case."
    elif intent == "offer":
        text = ("An offer for your next booking comes only after the problem is fixed, so it never replaces the fix "
                "itself.")
    elif intent == "damage":
        text = "Damage and safety issues go straight to a person. Tap Talk to a person and a case manager calls within 30 minutes."
    else:
        text = ("I can answer questions about this booking: refunds, fees, the free redo, choosing a professional, "
                "or talking to a person.")
    return Reply(text, intent, "fixed", run_gates(text, {**facts, "rules": "48 hours, 30 minutes, 3 to 5 days, 8 AM to 10 PM"}))
