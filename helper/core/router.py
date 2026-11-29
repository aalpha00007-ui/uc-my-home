"""Picks the right tool for what the customer typed.

Order of decisions:
  1. Safety words (gas smell, sparks, shock, smoke) always go to the safety tool. Code decides, not a model.
  2. Requests the helper must not handle (book, cancel, refund, prices, contacting a professional) go to
     the out-of-scope tool, which says so plainly.
  3. Everything else: a small trained text model (or Gemini, if a key is set) picks between
     triage / due / checklist / coverage. If it isn't sure, the app asks the customer instead of guessing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline, make_union

from . import problems

TOOLS = {
    "triage": "Is a professional needed? (what to try first)",
    "due": "What's due, and when",
    "checklist": "What a good job includes",
    "coverage": "Does Urban Company do this?",
    "safety": "Safety first",
    "out_of_scope": "Things this helper doesn't do",
}
ASKABLE = ["triage", "due", "checklist", "coverage"]
TRAIN = Path(__file__).resolve().parents[1] / "model" / "intents.csv"
SURE = 0.45

SAFETY = re.compile(
    r"gas (smell|leak|ki)|smell\w* (of |like )?gas|lpg|gas pipe|hiss\w*|cylinder (is )?leak|"
    r"spark\w*|burn\w* smell|burning|smoke|fire|caught fire|\bshock\b|current (lag|maar|aa)|"
    r"(gives?|giving|getting|lag\w*|maar\w*) (a |me )?(small |little |mild )?(electric )?current|short circuit|"
    r"melt\w*|socket is hot|switch(board)? is hot|water (is )?(falling |dripping )?on (the )?(electric|switch|board)|"
    r"bang|"
    # Hinglish: spark, smoke, fire, shock, burning smell, a hissing cylinder
    r"chingari|dhuu?a+n|dhuwan|\baag\b|jhatka|jal (raha|rahi|gaya|gayi)|jalne ki|"
    r"cylinder\b.{0,40}(\bs{3,}\b|awaa?z|aawaz|leak|boo\b|badbu)|\bs{3,}\b", re.I)
OUT_OF_SCOPE = re.compile(
    r"^\s*(please\s+)?(book|cancel|reschedule)\b|\b(book (an?|the|it|for|me|my|same)|make a booking|can you book|confirm my booking|cancel|reschedul\w*|refund|"
    r"discount|coupon|promo|cheaper|price|prices|cost|charges?|kitna|how much|payment|invoice|track my|"
    r"(call|message|contact|whatsapp|talk to|tell) (the |my )?(pro|professional|technician|cleaner|plumber|electrician|"
    r"carpenter|beautician|customer care)|"
    r"send the same|change my address|rate the|"
    # Hinglish: book or cancel it for me, what it costs, give me their number
    r"book (kar|karo|karna|karwa)\w*|booking (kar|karo|cancel)\w*|slot book|cancel (kar|karo)\w*|"
    r"reschedule (kar|karo)\w*|kitne (ka|ki|paise|rupay\w*|rupees|rs)|kitne paise|paise (kitne|lagenge)|"
    r"ka rate|rate (kya|kitna|batao)|rate card|kharcha|number (de|do|dena|bhej\w*)|(ka|ki) number|"
    r"call (kar|karo|karwa)\w*)\b", re.I)


@dataclass
class Decision:
    tool: str
    confidence: float
    by: str
    reason: str
    options: list = field(default_factory=list)   # [(tool, prob)] when unsure

    @property
    def unsure(self) -> bool:
        return self.tool == "ask"


# Cue words nudge the model's scores (a prior from plain rules); the model still has the final say.
CUES = {
    "due": re.compile(r"how often|when (should|is|do)|\bkab\b|is it time|\bdue\b|next \d+ months|before (summer|winter)|"
                      r"this (winter|summer|month)|coming up|frequency|how many times", re.I),
    "checklist": re.compile(r"should (include|happen|have)|what to (check|look|watch)|done (properly|right|well)|"
                            r"is (that|this|it) (right|needed|necessary|true)|do i (really )?need (it|that|this)|"
                            r"wants to (change|refill|replace)|says .* (needs?|low)|checklist|kya kya", re.I),
    "coverage": re.compile(r"urban company|\buc\b|on the app|available on|does .* (do|offer|have|repair|clean)|"
                           r"can (i|you) (get|find)", re.I),
}
CUE_WEIGHT = 0.35


def build():
    features = make_union(TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True),
                          TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True))
    return make_pipeline(features, LogisticRegression(max_iter=3000, C=6, class_weight="balanced"))


@lru_cache(maxsize=1)
def model():
    df = pd.read_csv(TRAIN)
    df = df[df["tool"].isin(ASKABLE)]          # safety and scope are rules, never left to the model
    m = build()
    m.fit(df["text"], df["tool"])
    return m


def training_size() -> int:
    df = pd.read_csv(TRAIN)
    return int(df["tool"].isin(ASKABLE).sum())


def by_model(text: str) -> Decision:
    m = model()
    raw = dict(zip(m.classes_, m.predict_proba([text])[0]))
    cued = [tool for tool, pattern in CUES.items() if pattern.search(text)]
    for tool in cued:
        raw[tool] += CUE_WEIGHT
    total = sum(raw.values())
    probs = sorted(((k, v / total) for k, v in raw.items()), key=lambda x: -x[1])
    (top, p1), (second, p2) = probs[0], probs[1]
    # A clear match to a known problem is strong evidence for triage.
    best = problems.match(text, 1)[0]
    if top != "triage" and not cued and best[1] >= 0.55 and p1 < 0.6:
        return Decision("triage", best[1], "trained model + problem match",
                        f"the words match a known problem ('{problems.BY_KEY[best[0]].title}')")
    if top == "triage" and best[1] >= 0.55:
        return Decision("triage", max(p1, best[1]), "trained model + problem match",
                        f"the words match a known problem ('{problems.BY_KEY[best[0]].title}')")
    if p1 < SURE or p1 - p2 < 0.12:
        return Decision("ask", p1, "trained model", "the model wasn't sure", [(top, p1), (second, p2)])
    by = "trained model + cue words" if top in cued else "trained model"
    return Decision(top, p1, by, f"{p1:.0%} sure it's a '{TOOLS[top]}' question")


def by_llm(text: str, llm) -> Decision | None:
    system = ("You route a home-care helper's questions. Pick exactly one tool:\n"
              "triage = something at home is broken or not working; due = when something should be serviced or "
              "how often; checklist = what a good job includes or whether a technician's suggestion is needed; "
              "coverage = whether Urban Company offers a service. "
              'Reply as JSON: {"tool": "...", "confidence": 0-1, "reason": "short"}')
    try:
        out = llm.json(system, text)
    except Exception as e:  # noqa: BLE001  any failure falls back to the trained model
        llm.last_error = getattr(llm, "last_error", None) or str(e)[:160]
        return None
    tool = str(out.get("tool", "")).strip()
    if tool not in ASKABLE:
        llm.last_error = f"Gemini picked a tool that doesn't exist ('{tool[:30]}')"
        return None
    conf = float(out.get("confidence", 0.7) or 0.7)
    if conf < SURE:
        return Decision("ask", conf, f"Gemini ({llm.last_model})", "Gemini wasn't sure", [(tool, conf)])
    return Decision(tool, conf, f"Gemini ({llm.last_model})", str(out.get("reason", ""))[:120])


def decide(text: str, llm=None) -> Decision:
    t = text.strip()
    if SAFETY.search(t):
        return Decision("safety", 1.0, "safety rule", f"safety words found ('{SAFETY.search(t).group(0)}')")
    if OUT_OF_SCOPE.search(t):
        return Decision("out_of_scope", 1.0, "scope rule", f"asks for something the helper doesn't do "
                        f"('{OUT_OF_SCOPE.search(t).group(0)}')")
    if llm is not None and getattr(llm, "available", False):
        d = by_llm(t, llm)
        if d is not None:
            return d
        d = by_model(t)
        d.by = f"{d.by} (Gemini didn't answer: {str(getattr(llm, 'last_error', '') or 'no reply')[:90]})"
        return d
    return by_model(t)
