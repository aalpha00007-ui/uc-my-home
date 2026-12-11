"""Describe your home: reads what the customer types and turns it into the answers the care list already uses.

AI reads, code decides (the same split as the discovery engine):
  1. A small text model, trained inside the app with no API key (scikit-learn: TF-IDF over words and letter
     groups, then logistic regression), reads every short run of words and says what it is about: an
     appliance, the deep clean, pest control, pests, pets, kids, renting or owning, hard water or frying.
     Letter groups let it read spelling slips and Hinglish ("geezer", "purifer", "kiraye ka flat").
  2. Plain rules read dates ("last March", "6 mahine pehle", "don't remember") and words like "no" or "nahi".
  3. Code checks every answer before the app uses it (see check()): allowed values only, a word-for-word quote
     from what the customer typed, a date only for a thing named next to it, two different answers for one
     thing cancel out, and the booking beats the description. The customer sees what was read and can change it.
Nothing leaves the browser session.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline, make_union

from .home import RHYTHMS

MODEL_DIR = Path(__file__).resolve().parents[1] / "model"
PHRASES = MODEL_DIR / "home_phrases.csv"
COMMON = MODEL_DIR / "common_words.txt"

APPLIANCES = ["ac", "ro", "geyser", "chimney", "sofa", "washer"]
DATED = ["ac", "ro", "geyser", "chimney", "sofa", "deep_clean", "pest_control"]
WHEN = ["This month", "~3 months", "~6 months", "~1 year", "Over a year", "Don't know"]
CUSTOM = "Custom"
SURE = 0.6          # the model must be at least this sure that a run of words names a topic
MAX_WINDOW = 3      # runs of up to 3 words
WEIGHTS = {"phrase": 3.0, "common": 0.3, "C": 32.0}


def widget(topic: str) -> str:
    """The app's 'Last done?' widget for a dated topic."""
    return "w_pest" if topic == "pest_control" else f"w_{topic}"


ALLOWED = {**{f"has_{a}": {True, False} for a in APPLIANCES}, **{widget(t): set(WHEN) for t in DATED},
           "sofa_who": {"Pets", "Small kids", "Neither"}, "owned_p": {"Rented", "Owned"}, "pests_p": {"Yes", "No"},
           "hard": {"Yes", "No"}, "fried_p": {"Yes", "No"}, "rhythm": set(RHYTHMS) | {CUSTOM},
           "rhythm_months": set(range(1, 25))}

NAMES = {"ac": "AC", "ro": "Water purifier", "geyser": "Geyser", "chimney": "Kitchen chimney", "sofa": "Fabric sofa",
         "washer": "Washing machine", "deep_clean": "Deep clean", "pest_control": "Pest control"}
LABELS = {**{f"has_{a}": NAMES[a] for a in APPLIANCES},
          **{widget(t): f"{NAMES[t]}: last done" for t in DATED},
          "sofa_who": "Pets or small kids", "owned_p": "Your home is", "pests_p": "Seen pests",
          "hard": "Hard water", "fried_p": "Lots of frying", "rhythm": "Deep clean: how often",
          "rhythm_months": "Deep clean: every how many months"}


@dataclass
class Answer:
    field: str
    value: object
    quote: str          # word for word from the customer's text
    by: str             # "model", "model + date rules" or "rules"
    span: tuple = ()    # token positions the answer came from (internal)


@dataclass
class Reading:
    answers: list[Answer] = field(default_factory=list)
    dropped: list[tuple[str, str]] = field(default_factory=list)   # (what, why it was not used)
    unread: list[str] = field(default_factory=list)                # parts that gave no answer

    def state(self) -> dict:
        """Field -> value, ready to put into the app's widgets."""
        return {a.field: a.value for a in self.answers}


# ================================================================== the model
@lru_cache(maxsize=1)
def model():
    """Trained in a second or two when the app starts. No key, no download, nothing sent anywhere."""
    df = pd.read_csv(PHRASES)
    words = [w.strip() for w in COMMON.read_text().splitlines() if w.strip() and not w.startswith("#")]
    df = pd.concat([df, pd.DataFrame({"text": words, "label": "none"})], ignore_index=True)
    # Hand-written phrases count more than the long list of everyday words, so a phrase written down as
    # "nothing to do with the home" (heater, water, leather sofa) stays that way.
    weight = [WEIGHTS["phrase"]] * (len(df) - len(words)) + [WEIGHTS["common"]] * len(words)
    pipe = make_pipeline(
        make_union(TfidfVectorizer(analyzer="word", ngram_range=(1, 2), token_pattern=r"[a-z0-9'./-]+"),
                   TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)),
        LogisticRegression(max_iter=3000, C=WEIGHTS["C"]))
    pipe.fit(df["text"].str.lower(), df["label"], logisticregression__sample_weight=weight)
    return pipe


# ================================================================== words and dates
TOKEN = re.compile(r"[a-z0-9]+(?:[.'/-][a-z0-9]+)*\.?")
FUNCTION = {"a", "an", "the", "my", "our", "we", "i", "have", "has", "had", "is", "are", "was", "were", "it", "its",
            "this", "that", "there", "of", "in", "on", "at", "for", "to", "with", "and", "or", "no", "not", "don't",
            "dont", "do", "does", "hai", "hain", "ka", "ki", "ke", "ko", "mein", "me", "se", "bhi", "aur", "some",
            "any", "also", "both", "dono", "very", "so", "too", "got", "get", "use", "us", "your", "mera", "mere",
            "meri", "hamara", "hamare", "apna", "apne", "nahi", "nahin", "nhi", "nai", "never", "without", "zero"}
CONTRAST = {"but", "lekin", "magar", "however", "though", "except", "although"}
CONNECTORS = {"and", "aur", "&", "or", "the", "a", "an", "my", "our", "both", "dono", "plus", "bhi", "ki", "ka", "ke",
              "two", "2", "all", "with", "n", "+"}
SERVICE = re.compile(r"servic|clean|saaf|safai|wash|dhul|dho|check|repair|chang|badl|replac|done|karwa|karay|kara\b|"
                     r"\bhua\b|\bhui\b|\bhue\b|fix|install|lag|shampoo|treat|spray|last (one|time|done|service)")
NEG_OWN_BEFORE = re.compile(r"\b(no|without|zero|don'?t have|do not have|doesn'?t have|dont own|don'?t own|not have|"
                            r"haven'?t got|never had)\b")
NEG_AFTER = re.compile(r"^\W*(?:(?:bhi|to|toh|ka|ki|is|are)\s+)?(?:nahi|nahin|nhi|nai|not there|isn'?t there|none)\b")
NEG_ANY = re.compile(r"\b(no|not|never|without|zero|none|don'?t|dont|doesn'?t|didn'?t|haven'?t|nahi|nahin|nhi|nai|"
                     r"koi nahi)\b")
PENDING = re.compile(r"\b(pending|due|overdue|baaki|baki)\b")
OTHER = re.compile(r"\b(other|another|second|dusra|dusre|dusri)\b")
LIGHT = re.compile(r"\b(light|little|less|rarely|hardly|barely|kam|not much|boil|boiled|steam|steamed|mostly boil)\b")
LEATHER = re.compile(r"\b(leather|leatherette|rexine)\b")
PERSON = re.compile(r"\b(son|daughter|kid|kids|baby|boy|girl|beta|beti|bachcha|baccha|bacha|child|toddler|twins)\b")

NUMW = {"a couple of": 2, "couple of": 2, "a few": 3, "few": 3, "half a": 0.5, "half an": 0.5, "a": 1, "an": 1,
        "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        "eleven": 11, "twelve": 12, "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5,
        "chhe": 6, "che": 6, "chheh": 6, "chhah": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10, "dedh": 1.5,
        "dhai": 2.5}
NUM = r"(?P<n>\d+(?:\.\d+)?|" + "|".join(re.escape(k) for k in sorted(NUMW, key=len, reverse=True)) + r")"
UNIT = (r"(?P<u>months?|mnths?|mths?|mahine|mahina|mahino|mahinon|mhine|years?|yrs?|saal|sal|varsh|weeks?|wks?|"
        r"hafte|hafta|hafton|days?|din|dino|dinon)")
UNIT_MONTHS = {"m": 1, "y": 12, "s": 12, "v": 12, "w": 0.25, "h": 0.25, "d": 1 / 30}
AGO = r"(?:\s*(?P<ago>ago|back|before|earlier|pehle|pahle|phle|pehele|se|ho gaye|ho gaya|hogaye|huye|hue|hua|hui))?"
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
DIWALI = {2023: (11, 12), 2024: (10, 31), 2025: (10, 20), 2026: (11, 8), 2027: (10, 29), 2028: (10, 17)}
SEASON = {"summer": 5, "garmi": 5, "winter": 1, "sardi": 1, "monsoon": 8, "barsaat": 8, "rains": 8}

RHYTHM_RE = re.compile(
    r"\b(?:(?:every|har|each|once (?:in|every)|ek baar har)\s+(?:(?P<n>\d+|" + "|".join(NUMW) + r")\s+)?"
    r"(?P<u>months?|mahine|mahina|weeks?|years?|saal|quarter)"
    r"|(?P<n2>\d+|" + "|".join(NUMW) + r")\s+(?:mahine|months?)\s+(?:mein|me|mai|in)\s+(?:ek|1|one)\s+(?:baar|bar|time)"
    r"|(?P<twice>twice a year|saal mein do baar|do baar saal mein|2 times a year|two times a year)"
    r"|(?P<once>once a year|saal mein ek baar|yearly|annually|every year|har saal)"
    r"|(?P<quarterly>quarterly)|(?P<monthly>monthly|har mahine|every month)"
    r"|(?P<needed>only when (?:it'?s |it is |its )?(?:needed|required|dirty)|when needed|as needed|as and when|"
    r"jab (?:bhi )?(?:zaroorat|zarurat|jarurat)))\b")
AGE_RE = re.compile(r"\b(?:\d+|" + "|".join(NUMW) + r")\s*-?\s*(?:years?|yrs?|saal|months?|mahine)\s*-?\s*(?:old|ka|ki|ke)\b")

TIME_RES = [
    ("dk", re.compile(r"\b(?:never|kabhi (?:bhi )?(?:nahi|nhi|nahin)|don'?t remember|dont remember|do not remember|"
                      r"can'?t remember|cannot remember|not sure|no idea|don'?t know|dont know|do not know|"
                      r"yaad (?:nahi|nhi|nahin)|pata (?:nahi|nhi|nahin)|idk|forgot|no clue)\b")),
    ("long", re.compile(r"\b(?:(?:over|more than|above|over one|more than one)\s+(?:a|1|one|an)\s+(?:year|yr|saal)|"
                        r"years ago|ages ago|ages|a long time(?: ago| back)?|long time(?: ago| back)?|very long|"
                        r"bahut (?:time|samay|din|pehle)|kaafi (?:time|samay|din|pehle)|"
                        r"(?:ek )?saal (?:se|bhar se) (?:zyada|jyada|upar))\b")),
    ("num", re.compile(r"(?P<pre>\b(?:in|within|after|for|next|since|per|in the last|in last|from)\s+)?\b" + NUM +
                       r"(?:\s*(?:-|to)\s*\d+)?\s*-?\s*" + UNIT + r"\b" + AGO)),
    ("last", re.compile(r"\b(?:last|past|previous|pichle|pichhle|pichla|pichli|pichhli|pichhla)\s+(?P<w>month|mahine|"
                        r"mahina|year|yr|saal|sal|week|hafte|hafta|summer|garmi|garmiyon|winter|sardi|sardiyon|monsoon|"
                        r"barsaat|diwali)\b")),
    ("this", re.compile(r"\b(?:(?:this|is)\s+(?:month|mahine|week|hafte)|yesterday|today|aaj|kal|day before yesterday|"
                        r"few days (?:ago|back)|couple of days (?:ago|back)|just now|abhi abhi|"
                        r"just (?:got|had|did|done|serviced|cleaned|installed|changed|bought))\b")),
    ("month", re.compile(r"\b(?P<cue>in |last |this |since |on |early |late |mid )?(?P<mon>jan(?:uary)?|feb(?:ruary)?|"
                         r"mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|"
                         r"dec(?:ember)?)(?:\s+(?P<yr>20\d\d))?(?P<mein> (?:mein|me|mai))?\b")),
    ("season", re.compile(r"\b(?P<cue>before|in|during|last|this|pichli|pichhli)\s+(?:the\s+)?(?P<s>summer|garmi|"
                          r"garmiyon|winter|sardi|sardiyon|monsoon|barsaat|rains)s?\b")),
    ("diwali", re.compile(r"\b(?P<cue>before |after |on |at |during |since )?diwali(?P<post> se pehle| ke pehle| ke baad| pe| "
                          r"par| ke time| mein| me)?\b")),
]


def bucket(months: float) -> str:
    """Months since it was done -> the card's one-tap answer. Ties go to the earlier answer, so a date read from
    words never makes something look more overdue than the words say."""
    if months < 1.5:
        return "This month"
    if months < 4.5:
        return "~3 months"
    if months <= 9:
        return "~6 months"
    if months < 15:
        return "~1 year"
    return "Over a year"


def _months_since(y: int, m: int, d: int, today: date) -> float:
    return (today - date(y, m, d)).days / 30.4


def _recent(month: int, today: date, day: int = 15) -> tuple[int, int, int]:
    """The latest (year, month, day) on or before today for a month of the year."""
    y = today.year if (month, day) <= (today.month, today.day) or month < today.month else today.year - 1
    if month == today.month and day > today.day:
        day = 1
    return y, month, day


def read_time(kind: str, m: re.Match, text: str, today: date) -> float | str | None:
    """Months since it was done, 'dk' for don't know, or None when the words don't give a date."""
    if kind == "dk":
        return "dk"
    if kind == "long":
        return 15
    if kind == "this":
        return 0
    if kind == "num":
        n = m["n"]
        n = float(n) if n[0].isdigit() else NUMW[n]
        months = n * UNIT_MONTHS[m["u"][0]]
        pre = (m["pre"] or "").strip()
        if pre in ("in", "within", "for", "since", "in the last", "in last") and not (NEG_ANY.search(text) or PENDING.search(text)):
            return None                                     # "in 6 months" with no "not": not a date
        if pre in ("after", "next", "per", "from") or (not m["ago"] and n == 1 and m["u"][0] in "wd"):
            return None
        return months
    if kind == "last":
        w = m["w"]
        if w.startswith(("month", "mahin")):
            return 1
        if w.startswith(("year", "yr", "saal", "sal")):
            return 12
        if w.startswith(("week", "haft")):
            return 0.25
        if w == "diwali":
            y = max(k for k, (mo, d) in DIWALI.items() if date(k, mo, d) <= today)
            return _months_since(y, *DIWALI[y], today)
        mo = next(v for k, v in SEASON.items() if w.startswith(k))
        return _months_since(*_recent(mo, today), today)
    if kind == "month":
        mon = m["mon"]
        if mon in ("may", "mar") and not (m["cue"] or m["yr"] or m["mein"]):
            return None                                     # "may" and "mar" are everyday words
        mo = MONTHS.index(mon[:3]) + 1
        if m["yr"]:
            y = int(m["yr"])
            return None if date(y, mo, 1) > today else _months_since(y, mo, 15 if (y, mo) != (today.year, today.month) else 1, today)
        if (m["cue"] or "").strip() == "last" and mo >= today.month:
            return _months_since(today.year - 1, mo, 15, today)
        return _months_since(*_recent(mo, today), today)
    if kind == "season":
        mo = next(v for k, v in SEASON.items() if m["s"].startswith(k))
        if m["cue"] == "before":
            mo = {5: 3, 1: 11, 8: 6}[mo]
        return _months_since(*_recent(mo, today), today)
    if kind == "diwali":
        y = max(k for k, (mo, d) in DIWALI.items() if date(k, mo, d) <= today)
        shift = -0.5 if (m["cue"] or "").strip() == "before" or (m["post"] or "").strip() in ("se pehle", "ke pehle") else 0
        return max(0.0, _months_since(y, *DIWALI[y], today) - shift)
    return None


def read_rhythm(m: re.Match) -> tuple[str, int | None]:
    if m["needed"]:
        return "Only when it's needed", None
    if m["twice"]:
        n = 6
    elif m["once"]:
        n = 12
    elif m["quarterly"]:
        n = 3
    elif m["monthly"]:
        n = 1
    else:
        raw = m["n"] or m["n2"]
        n = 1 if not raw else (int(raw) if raw.isdigit() else NUMW[raw])
        unit = m["u"] or "month"
        n = n * 12 if unit.startswith(("year", "saal")) else n * 3 if unit == "quarter" else n
        if unit.startswith("week"):
            return "", None                                 # weekly is a habit, not a deep clean
    n = int(round(n))
    named = {2: "Every 2 months", 3: "Every 3 months", 4: "Every 4 months", 6: "Every 6 months"}
    if n in named:
        return named[n], None
    return (CUSTOM, n) if 1 <= n <= 24 else ("", None)


# ================================================================== reading
@dataclass
class _Mention:
    topic: str
    a: int            # first token
    b: int            # last token + 1
    p: float
    neg: bool = False


@dataclass
class _Time:
    a: int
    b: int
    value: float | str


def _tokens(norm: str) -> list[tuple[str, int, int]]:
    out = []
    for m in TOKEN.finditer(norm):
        t = m.group().rstrip(".") if not re.fullmatch(r"(?:[a-z]\.)+", m.group()) else m.group()
        out.append((t, m.start(), m.start() + len(t)))
    return out


def _clauses(norm: str, toks) -> list[list[int]]:
    clauses, cur = [], []
    for i, (t, s, _) in enumerate(toks):
        gap = norm[toks[i - 1][2]:s] if i else ""
        if cur and (re.search(r"[.;!?\n]|,", gap) or t in CONTRAST):
            clauses.append(cur)
            cur = []
        cur.append(i)
    if cur:
        clauses.append(cur)
    return clauses


def _tok_span(toks, s: int, e: int) -> tuple[int, int] | None:
    idx = [i for i, (_, a, b) in enumerate(toks) if a < e and b > s]
    return (idx[0], idx[-1] + 1) if idx else None


def read(text: str, today: date, booked: str | None = None, clf=None) -> Reading:
    """Read a description. `booked` is the job just done (its date comes from the booking, not the text).
    `clf` swaps the model for another classifier (the eval uses a keyword list to compare)."""
    out = Reading()
    if not text or not text.strip():
        return out
    norm = text.lower().translate(str.maketrans("’‘`“”", "'''\"\""))
    toks = _tokens(norm)
    if not toks:
        return out
    clauses = _clauses(norm, toks)
    clause_of = {i: c for c, idx in enumerate(clauses) for i in idx}

    # ---- rules first: rhythms, ages and dates, so their words aren't read as anything else
    masked = set()
    rhythms = []          # (clause, value, months, token span)
    kids_from_age = []
    for m in RHYTHM_RE.finditer(norm):
        sp = _tok_span(toks, m.start(), m.end())
        if sp:
            masked.update(range(*sp))
            rhythms.append((clause_of[sp[0]], *read_rhythm(m), sp))
    for m in AGE_RE.finditer(norm):
        sp = _tok_span(toks, m.start(), m.end())
        if sp and not masked.intersection(range(*sp)):
            masked.update(range(*sp))
            near = norm[max(0, m.start() - 15):m.end() + 25]
            n = re.match(r"\d+|[a-z]+", m.group()).group()
            age = int(n) if n.isdigit() else NUMW.get(n, 99)
            if PERSON.search(near) and (age <= 10 or "month" in m.group() or "mahine" in m.group()):
                kids_from_age.append(sp)
    times = []
    taken = set()
    for kind, rx in TIME_RES:
        for m in rx.finditer(norm):
            sp = _tok_span(toks, m.start(), m.end())
            if not sp or masked.intersection(range(*sp)) or taken.intersection(range(*sp)):
                continue
            clause_text = " ".join(toks[i][0] for i in clauses[clause_of[sp[0]]])
            v = read_time(kind, m, clause_text, today)
            if v is None:
                continue
            times.append(_Time(*sp, v))
            taken.update(range(*sp))
    masked |= taken

    # ---- the model: what is each short run of words about?
    windows = []
    for idx in clauses:
        for n in range(1, MAX_WINDOW + 1):
            for k in range(len(idx) - n + 1):
                span = idx[k:k + n]
                if masked.intersection(span):
                    continue
                windows.append((span[0], span[-1] + 1))
    mentions: list[_Mention] = []
    if windows:
        pipe = clf or model()
        texts = [" ".join(toks[i][0] for i in range(a, b)) for a, b in windows]
        probs = pipe.predict_proba(texts)
        classes = list(pipe.classes_)
        cands = []
        for (a, b), pr in zip(windows, probs):
            j = pr.argmax()
            if classes[j] != "none" and pr[j] >= SURE:
                cands.append((pr[j] + 0.03 * (b - a - 1), _Mention(classes[j], a, b, float(pr[j]))))
        used = set()
        for _, mm in sorted(cands, key=lambda x: -x[0]):
            if used.intersection(range(mm.a, mm.b)):
                continue
            used.update(range(mm.a, mm.b))
            # keep the words that carry the meaning: "have a geyser" -> "geyser", so "don't" sits before it
            while mm.b - mm.a > 1 and toks[mm.a][0] in FUNCTION:
                mm.a += 1
            while mm.b - mm.a > 1 and toks[mm.b - 1][0] in FUNCTION:
                mm.b -= 1
            mentions.append(mm)
    mentions.sort(key=lambda x: x.a)

    def quote(a: int, b: int) -> str:
        return text[toks[a][1]:toks[b - 1][2]].strip()

    found: dict[str, list[tuple[object, str, str]]] = {}

    def add(fld, value, a, b, by):
        found.setdefault(fld, []).append((value, quote(a, b), by, (a, b)))

    # ---- what each mention says
    for mm in mentions:
        before = norm[toks[max(0, mm.a - 3)][1]:toks[mm.a][1]]
        after = norm[toks[mm.b - 1][2]:toks[min(len(toks) - 1, mm.b + 2)][2]] if mm.b < len(toks) else ""
        clause = clauses[clause_of[mm.a]]
        a0 = max(clause[0], mm.a - 3)
        if mm.topic in APPLIANCES or mm.topic == "deep_clean" or mm.topic == "pest_control":
            own_neg = bool(NEG_OWN_BEFORE.search(before)) and not SERVICE.search(before)
            own_neg = own_neg or (bool(NEG_AFTER.search(after)) and not SERVICE.search(after.split("nah")[0]))
            mm.neg = own_neg
            if mm.topic == "sofa":
                near = norm[toks[max(0, mm.a - 2)][1]:toks[min(len(toks) - 1, mm.b + 2)][2]]
                if LEATHER.search(near):
                    out.dropped.append((NAMES["sofa"], f"'{quote(mm.a, mm.b)}' sounds like leather, which needs no "
                                        "deep clean"))
                    mm.topic = "_skip"
                    continue
            if mm.topic in APPLIANCES:
                add(f"has_{mm.topic}", not own_neg, a0 if own_neg else mm.a,
                    mm.b + (2 if own_neg and NEG_AFTER.search(after) else 0), "model")
            continue
        window = norm[toks[max(clause[0], mm.a - 3)][1]:toks[min(clause[-1], mm.b + 2)][2]]
        neg = bool(NEG_ANY.search(window))
        a1 = max(clause[0], mm.a - 3)
        mention_text = " ".join(toks[i][0] for i in range(mm.a, mm.b))
        if mm.topic == "pets":
            add("_pets", not neg, a1 if neg else mm.a, mm.b, "model")
        elif mm.topic == "kids":
            add("_kids", not neg, a1 if neg else mm.a, mm.b, "model")
        elif mm.topic == "rent":
            add("owned_p", "Owned" if neg else "Rented", a1 if neg else mm.a, mm.b, "model")
        elif mm.topic == "own":
            add("owned_p", "Rented" if neg else "Owned", a1 if neg else mm.a, mm.b, "model")
        elif mm.topic == "pests":
            add("pests_p", "No" if neg else "Yes", a1 if neg else mm.a, mm.b, "model")
        elif mm.topic == "hard_water":
            soft = "soft" in mention_text
            add("hard", "No" if (neg or soft) else "Yes", a1 if neg else mm.a, mm.b, "model")
        elif mm.topic == "frying":
            light = bool(LIGHT.search(window)) or neg
            add("fried_p", "No" if light else "Yes", a1 if light else mm.a, mm.b, "model")
    for sp in kids_from_age:
        add("_kids", True, *sp, "rules")

    # ---- dates go to the thing named next to them
    dated = [mm for mm in mentions if mm.topic in DATED and not mm.neg]

    def groups_in(c: int) -> list[list[_Mention]]:
        ms = [mm for mm in dated if clause_of[mm.a] == c]
        gs = []
        for mm in ms:
            if gs:
                between = [toks[i][0] for i in range(gs[-1][-1].b, mm.a)]
                if all(t in CONNECTORS for t in between):
                    gs[-1].append(mm)
                    continue
            gs.append([mm])
        return gs

    dated_groups = {}     # id(group) -> (time, group)
    extra = []
    clause_groups = {c: groups_in(c) for c in range(len(clauses))}
    for c, idx in enumerate(clauses):
        ts = [t for t in times if clause_of[t.a] == c]
        gs = clause_groups[c]
        clause_text = " ".join(toks[i][0] for i in idx)
        cue = bool(SERVICE.search(clause_text))
        for t in ts:
            target = None
            before = [g for g in gs if g[-1].b <= t.a and id(g) not in dated_groups
                      and not any(o.a >= g[-1].b and o.b <= t.a for o in ts if o is not t)]
            if before:
                target = before[-1]
            elif cue:
                after = [g for g in gs if g[0].a >= t.b and id(g) not in dated_groups]
                target = after[0] if after else None
                if target is None and not gs:
                    # nothing named in this part: the last thing named earlier, if it has no date yet
                    for back in range(c - 1, max(-1, c - 4), -1):
                        if clause_groups[back]:
                            g = clause_groups[back][-1]
                            target = g if id(g) not in dated_groups else None
                            break
            if target is None and not gs and (OTHER.search(clause_text) or cue):
                # "I don't remember the other": a second answer about something already dated
                for back in range(c - 1, max(-1, c - 4), -1):
                    if clause_groups[back]:
                        g = clause_groups[back][-1]
                        if id(g) in dated_groups and OTHER.search(clause_text):
                            extra.append((t, g))
                        break
                continue
            if target is not None:
                dated_groups[id(target)] = (t, target)
            elif before_any := [g for g in gs if g[-1].b <= t.a]:
                extra.append((t, before_any[-1]))   # a second date for the same thing: both get dropped
    for t, g in list(dated_groups.values()) + extra:
        value = "Don't know" if t.value == "dk" else bucket(float(t.value))
        for mm in g:
            a, b = min(mm.a, t.a), max(mm.b, t.b)
            add(widget(mm.topic), value, a, b, "model + date rules")

    # ---- deep-clean rhythm, only when the deep clean is named in the same part
    for c, value, n, sp in rhythms:
        if not value:
            continue
        if any(mm.topic == "deep_clean" and clause_of[mm.a] == c for mm in mentions):
            add("rhythm", value, *sp, "rules")
            if value == CUSTOM:
                add("rhythm_months", n, *sp, "rules")

    # ---- pets and kids -> the sofa card's one question
    pets, kids = found.pop("_pets", []), found.pop("_kids", [])
    pv, kv = {v for v, *_ in pets}, {v for v, *_ in kids}
    if True in pv:
        found["sofa_who"] = [("Pets", q, by, sp) for v, q, by, sp in pets if v]
    elif True in kv:
        found["sofa_who"] = [("Small kids", q, by, sp) for v, q, by, sp in kids if v]
    elif pv == {False} and kv == {False}:
        both = pets + kids
        found["sofa_who"] = [("Neither", "; ".join(q for _, q, _, _ in both), "model",
                              (min(x[3][0] for x in both), max(x[3][1] for x in both)))]

    return check(found, text, out, booked, clauses, toks)


def check(found: dict, text: str, out: Reading, booked: str | None, clauses=None, toks=None) -> Reading:
    """The code gates. Nothing reaches the app unless it passes all of them."""
    low = text.lower().translate(str.maketrans("’‘`“”", "'''\"\""))
    for fld, vals in found.items():
        label = LABELS.get(fld, fld)
        values = {v for v, *_ in vals}
        # gate 1: one answer per thing. Two different answers cancel out and the card asks instead.
        if len(values) > 1:
            out.dropped.append((label, "two different answers (" + " / ".join(f"'{q}'" for _, q, *_ in vals) + ")"))
            continue
        value, q, by, span = vals[0]
        # gate 2: allowed values only
        if fld not in ALLOWED or value not in ALLOWED[fld]:
            out.dropped.append((label, f"'{value}' is not an answer the card can take"))
            continue
        # gate 3: the quote must be word for word in what the customer typed
        if any(part.strip().lower() not in low for part in q.split("; ")):
            out.dropped.append((label, "the words it came from aren't in the text"))
            continue
        out.answers.append(Answer(fld, value, q, by, span))
    state = {a.field: a for a in out.answers}
    # gate 4: no date for something the customer said they don't have
    for a in APPLIANCES:
        if state.get(f"has_{a}") and state[f"has_{a}"].value is False and widget(a) in state:
            out.answers.remove(state[widget(a)])
            out.dropped.append((LABELS[widget(a)], f"you said there's no {NAMES[a].lower()}"))
    # gate 5: the booking beats the description for the job just done
    if booked and widget(booked) in state and state[widget(booked)] in out.answers:
        out.answers.remove(state[widget(booked)])
        out.dropped.append((LABELS[widget(booked)], "your booking says this month"))
    # gate 6: a custom rhythm needs its number, and the number needs the custom rhythm
    if ("rhythm" in state) != ("rhythm_months" in state) and state.get("rhythm") and state["rhythm"].value == CUSTOM:
        out.answers.remove(state["rhythm"])
    if "rhythm_months" in state and (state.get("rhythm") is None or state["rhythm"].value != CUSTOM):
        if state["rhythm_months"] in out.answers:
            out.answers.remove(state["rhythm_months"])
    order = list(ALLOWED)
    out.answers.sort(key=lambda a: order.index(a.field) if a.field in order else 99)
    if clauses and toks:
        used = {i for a in out.answers if a.span for i in range(*a.span)}
        for idx in clauses:
            part = text[toks[idx[0]][1]:toks[idx[-1]][2]].strip()
            if len(part) > 3 and not used.intersection(idx):
                out.unread.append(part)
    return out


# ================================================================== the re-check shown in the app
AUDIT = ["Allowed answers only", "Word for word", "One answer per thing", "No date for something you don't have",
         "Your booking wins", "A custom rhythm has its number"]


def audit(r: Reading, text: str, booked: str | None = None) -> list[tuple[str, bool, str]]:
    """Checks the final answers again, apart from the gates in check(), so the app can show the customer what was
    checked: (check, passed, what it found). Every check must pass for every answer; the app shows any that don't."""
    low = text.lower().translate(str.maketrans("’‘`“”", "'''\"\""))
    got = {a.field: a for a in r.answers}
    n = len(r.answers)
    bad_value = [LABELS.get(a.field, a.field) for a in r.answers if a.field not in ALLOWED or a.value not in ALLOWED[a.field]]
    bad_quote = [LABELS.get(a.field, a.field) for a in r.answers
                 if not a.quote or any(p.strip().lower() not in low for p in a.quote.split("; "))]
    clashes = [what for what, why in r.dropped if why.startswith("two different answers")]
    dup = n - len(got)
    not_owned = [NAMES[a] for a in APPLIANCES if got.get(f"has_{a}") and got[f"has_{a}"].value is False
                 and widget(a) in got]
    booked_dated = bool(booked) and widget(booked) in got
    custom = got.get("rhythm") and got["rhythm"].value == CUSTOM
    rhythm_ok = bool(custom) == ("rhythm_months" in got)
    return [
        (AUDIT[0], not bad_value, f"{n - len(bad_value)} of {n} answers are choices the cards offer"),
        (AUDIT[1], not bad_quote, f"{n - len(bad_quote)} of {n} answers quote your exact words"),
        (AUDIT[2], dup == 0, (f"{len(clashes)} thing{'s' if len(clashes) != 1 else ''} with two different answers "
                              "left for the card to ask") if clashes else "no clashes"),
        (AUDIT[3], not not_owned, "no dates for anything you said you don't have"),
        (AUDIT[4], not booked_dated, "the job just done counts as this month" if booked else "no booking to check"),
        (AUDIT[5], rhythm_ok, "fine" if rhythm_ok else "a custom rhythm without its number"),
    ]
