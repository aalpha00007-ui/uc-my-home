"""My Home: what a customer sees right after an Urban Company job (course prototype).

Three steps: pick the job just done (an example home from the survey, or your own), say what's in the home (taps, or the customer's own words read by a small model
trained in the app), and see what the home needs in the next 90 days, with the reason and a public source for each.
It never books, never contacts anyone and never shows prices.
Start it with:  streamlit run my_home/app.py
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from core import care, coverage, ics, reader  # noqa: E402
from core.home import CITIES, RHYTHMS, SALON_RHYTHMS, Home, nice  # noqa: E402

CODE_LINK = "https://github.com/aalpha00007-ui/uc-my-home/tree/main/my_home"
LOG_LINK = "https://github.com/aalpha00007-ui/uc-my-home/blob/main/AI_EVIDENCE_LOG.md"
ENGINE_LINK = "https://uc-discovery.streamlit.app"
READER_LINK = "https://github.com/aalpha00007-ui/uc-my-home/blob/main/my_home/core/reader.py"
EVAL_DIR = os.path.join(APP_DIR, "eval")
IST = timezone(timedelta(hours=5, minutes=30))
TODAY = datetime.now(IST).date()

JOBS = {"AC service or repair": "ac", "Water purifier (RO) service": "ro", "Geyser service": "geyser",
        "Bathroom or kitchen cleaning": "deep_clean", "Full home cleaning": "deep_clean",
        "Sofa or mattress cleaning": "sofa", "Pest control": "pest", "Chimney cleaning": "chimney",
        "Salon or spa at home": "salon", "Plumber, electrician or carpenter": None, "Something else": None}
READER_BOOKED = {"pest": "pest_control"}     # the reader's name for a booked job, where it differs
KIT = {"AC": "ac", "Water purifier": "ro", "Geyser": "geyser", "Kitchen chimney": "chimney", "Fabric sofa": "sofa",
       "Washing machine": "washer"}
KIT_LABEL = {v: k for k, v in KIT.items()}
# One-tap answers to "when was it last done?", mapped onto the answers the care rules already understand.
QUICK_WHEN = {"This month": "This month", "~3 months": "3 months ago", "~6 months": "6 months ago",
              "~1 year": "About a year ago", "Over a year": "More than a year ago",
              "Don't know": "Never, or I don't remember"}
DATED = ["ac", "ro", "geyser", "chimney", "sofa", "deep_clean"]
CUSTOM = "Custom"
# Every answer a customer can give about the home. Starting over clears these: an answer left over from another
# home would be an answer this customer never gave.
ANSWER_KEYS = ["kit", "hard", "sofa_who", "fried_p", "rhythm", "rhythm_months", "rhythm_months_w", "pests_p",
               "owned_p", "salon_rhythm"] + [f"w_{k}" for k in DATED + ["pest", "salon"]]
VIEW_KEYS = ["dismissed", "remind_open", "reading", "read_text", "read_set", "order", "order_sig", "shown"]

SCENARIO = "An example home from the survey"
OWN = "My own home"
# One composite customer, built from what the research found (not one real person): cleaning is the most common job
# in the posts the discovery engine labelled, Delhi NCR the most-mentioned area (10 posts) and the most common in the
# screener survey (4 of 8 customers), where 5 of 8 Urban Company customers didn't know when their next AC service, deep clean or
# pest control was due,
# while those who didn't book again said they wait until something goes wrong. Its description is read by the same
# model a customer's words would be.
STORY = {
    "title": "Bathroom cleaning in Delhi NCR · doesn't know what's due next",
    "job": "Bathroom or kitchen cleaning", "city": "Delhi NCR",
    "story": "The bathroom clean went fine. They remember some dates but not others, and wait until something goes "
             "wrong before booking again.",
    "text": "We have an AC, last serviced in March. Kent RO, filter changed 6 months back. Geyser, not sure when it "
            "was last checked, and the taps get white marks. We have a dog and a fabric sofa, cleaned about a year "
            "ago. No cockroaches. We rent the flat."}

PILL = {care.DUE_NOW: ("#1e3a8a", "#dbeafe"), care.DUE_SOON: ("#1e3a8a", "#eef4ff"),
        care.NOT_SURE: ("#7c2d12", "#fff1e6"), care.LATER: ("#374151", "#f3f4f6"),
        care.HABIT: ("#374151", "#f3f4f6"), care.NOT_NEEDED: ("#065f46", "#e7f6ef"),
        care.ASK_OTHERS: ("#374151", "#f3f4f6"), "✓ Just done": ("#065f46", "#e7f6ef")}
DUE = {care.DUE_NOW, care.DUE_SOON}
NOTHING = {care.NOT_NEEDED, care.LATER, care.HABIT, care.ASK_OTHERS}

st.set_page_config(page_title="My Home · Urban Company prototype", page_icon="🏠", layout="centered")
st.markdown(
    "<style>div.block-container{padding-top:2rem}"
    ".pill{display:inline-block;padding:3px 9px;border-radius:999px;font-size:.8rem;font-weight:600;margin-left:6px}"
    ".src{font-size:.8rem;opacity:.75}</style>", unsafe_allow_html=True)


# ================================================================== small functions
def lc_first(s: str) -> str:
    """Lower-case the first letter for use mid-sentence, but keep words like AC, RO and MCB."""
    first = s.split(" ", 1)[0]
    return s if first.isupper() and len(first) > 1 else s[:1].lower() + s[1:]


def load_json(name: str) -> dict:
    try:
        with open(os.path.join(EVAL_DIR, name)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def golden_set() -> pd.DataFrame:
    """My hand-checked golden set (eval/golden_set.csv, built by eval/build_golden_set.py): one row per answer."""
    try:
        return pd.read_csv(os.path.join(EVAL_DIR, "golden_set.csv"), keep_default_na=False)
    except (OSError, ValueError):
        return pd.DataFrame()


def pill(status: str) -> str:
    fg, bg = PILL[status]
    return f"<span class='pill' style='color:{fg};background:{bg}'>{status}</span>"


def job_and_city() -> tuple[str, str]:
    """The job just done and the city. In the Urban Company app both come from the booking."""
    s = st.session_state
    if s.get("start") == OWN:
        return s.get("job_w", "Bathroom or kitchen cleaning"), s.get("city_w", "Pune")
    return STORY["job"], STORY["city"]


def clear_answers():
    s = st.session_state
    for k in ANSWER_KEYS + VIEW_KEYS:
        s.pop(k, None)
    s["kit"] = []           # the taps row is always on screen, so set it empty: dropping the key lets the browser resend old taps


def use_scenario():
    """The research scenario fills in its description; 'Show what's due next' then reads it."""
    clear_answers()
    st.session_state["desc"] = STORY["text"]


def change_start():
    s = st.session_state
    clear_answers()
    if s["start"] == SCENARIO:
        use_scenario()
    else:
        s["desc"] = ""


def read_words(text: str, job: str):
    """The reader turns the description into the same answers the taps give. Runs inside a button callback,
    before any widget is drawn, so it can fill the taps and the card questions."""
    s = st.session_state
    booked = JOBS[job]
    r = reader.read(text, TODAY, booked=READER_BOOKED.get(booked, booked))
    got = r.state()
    # A new description replaces what the last one said: answers that came only from the old words are cleared
    # first, so nothing the customer no longer says stays on a card. Their own taps are kept.
    before = s.get("read_set") or {}
    for fld in before.get("fields", []):
        s.pop(fld, None)
    kit = set(s.get("kit") or []) - set(before.get("kit_added", []))
    added = []
    for a in reader.APPLIANCES:
        if f"has_{a}" in got:
            label = KIT_LABEL[a]
            if got[f"has_{a}"]:
                if label not in kit:
                    added.append(label)
                kit.add(label)
            else:
                kit.discard(label)
    s["kit"] = [k for k in KIT if k in kit]
    fields = []
    for fld, value in got.items():
        if not fld.startswith("has_"):
            s[fld] = value
            fields.append(fld)
    if "rhythm_months" in got:
        s["rhythm_months_w"] = got["rhythm_months"]
        fields.append("rhythm_months_w")
    s["read_set"] = {"fields": fields, "kit_added": added}
    s["read_text"] = text
    s["read_id"] = s.get("read_id", 0) + 1
    s["reading"] = {"answers": [(a.field, a.value, a.quote) for a in r.answers], "dropped": r.dropped,
                    "unread": r.unread, "checks": reader.audit(r, text, READER_BOOKED.get(booked, booked))}


def show_list():
    """Step 3. Reads the description if it's new, then shows what's due next."""
    s = st.session_state
    job, city = job_and_city()
    text = (s.get("desc") or "").strip()
    if text and text != s.get("read_text"):
        read_words(text, job)
    elif not text:
        s.pop("reading", None)
        s["read_text"] = ""
    s["shown"] = True
    s["order_sig"] = None          # a fresh Show re-picks the top cards


def build_home(city: str, booked_key: str | None, kit: list) -> Home:
    """The home from what the customer tapped or wrote. Anything not given stays unknown, so it shows as Not sure."""
    s = st.session_state
    have = {KIT[k] for k in kit} | ({booked_key} if booked_key in KIT.values() else set())
    last = {}
    for key in DATED + ["pest", "salon"]:
        answer = s.get(f"w_{key}")
        if answer:                       # no tap = no answer, which the care list words differently from "Don't know"
            last[key] = QUICK_WHEN[answer]
    if booked_key:
        last[booked_key] = "This month"
    who = s.get("sofa_who")
    rhythm = s.get("rhythm")             # None until tapped: the care list doesn't guess one
    if rhythm == CUSTOM:
        n = s.get("rhythm_months")       # empty until the customer picks a number: no date, no guess
        rhythm = (f"Every {int(n)} month" + ("" if int(n) == 1 else "s")) if n else None
    yes_no = {"Yes": True, "No": False}
    return Home(city=city, owned={"Owned": True, "Rented": False}.get(s.get("owned_p")),
                household="Family with kids" if who == "Small kids" else "With flatmates",
                acs=1 if "ac" in have else 0, has_ro="ro" in have, has_geyser="geyser" in have,
                has_chimney="chimney" in have, has_fabric_sofa="sofa" in have, has_washer="washer" in have,
                has_pets=None if who is None else who == "Pets", pests_seen=yes_no.get(s.get("pests_p")),
                hard_water=s.get("hard") or "Don't know",
                cooks_fried=yes_no.get(s.get("fried_p")) if "chimney" in have else False,
                deep_clean_rhythm=rhythm,
                salon_rhythm=s.get("salon_rhythm") or "No fixed gap", last=last)


def reminder_date(i: care.Item, pinned: bool = False):
    """When to remind: a week before the date (the next day if it's due now). The job just done can be reminded
    even when its next date is more than a year away."""
    if pinned:
        return max(TODAY + timedelta(days=1), i.due - timedelta(days=7)) if i.due else None
    rem = ics.reminders([i], TODAY)
    return rem[0][0] if rem else None


def gcal_link(i: care.Item, pinned: bool = False) -> str | None:
    """A Google Calendar 'add event' link for one item. It opens the customer's own calendar; nothing is sent."""
    when = reminder_date(i, pinned)
    if not when:
        return None
    signs = ("\n\nSigns to check: " + "; ".join(i.signs) + ".") if i.signs else ""
    details = f"{i.why}{signs}\n\nA reminder you set yourself in My Home (a course prototype). Nothing was booked."
    return ("https://calendar.google.com/calendar/render?action=TEMPLATE"
            f"&text={quote('My Home: ' + ics.summary(i))}&dates={when:%Y%m%d}/{when + timedelta(days=1):%Y%m%d}"
            f"&details={quote(details)}")


def dismiss(key: str):
    st.session_state.setdefault("dismissed", set()).add(key)


def undismiss(key: str):
    st.session_state.setdefault("dismissed", set()).discard(key)


def toggle_remind(i: care.Item):
    """First tap on Remind me shows the calendar choices (Google, or Apple / Outlook); a second tap hides them."""
    open_ = st.session_state.setdefault("remind_open", set())
    if i.key in open_:
        open_.discard(i.key)
    else:
        open_.add(i.key)


def keep_months():
    """Copy the custom number to a key Streamlit doesn't clear, so it survives switching rhythms and back."""
    st.session_state["rhythm_months"] = st.session_state["rhythm_months_w"]


def nice_value(fld: str, value) -> str:
    if value == "Don't know":
        return "you don't remember"
    if fld == "rhythm_months":
        return f"every {value} months"
    if value is True:
        return "yes"
    if value is False:
        return "no"
    return str(value)


# ================================================================== what the reader understood
def show_reading():
    """Each answer with the words it came from, and the code checks it passed, so the customer can trust or fix it."""
    rd = st.session_state.get("reading")
    if not rd:
        return
    answers = [x for x in rd["answers"] if not (x[0] == "rhythm" and x[1] == CUSTOM)]
    with st.container(border=True):
        st.markdown(f"**What I read from your words** · {len(answers)} answer{'s' if len(answers) != 1 else ''}")
        if not answers:
            st.markdown("I couldn't find anything about your appliances, dates or home in that. Tap your appliances "
                        "above instead, or name them (AC, geyser, RO, chimney, sofa) and when each was last done.")
        else:
            rows = ["| | Read as | Your words |", "|---|---|---|"]
            for fld, value, words in answers:
                label = "Deep clean: how often" if fld == "rhythm_months" else reader.LABELS.get(fld, fld)
                rows.append(f"| **{label}** | {nice_value(fld, value)} | “{words.replace('|', '/')}” |")
            st.markdown("\n".join(rows))
        if rd["dropped"]:
            st.caption("Not used: " + "; ".join(f"{what} ({why})" for what, why in rd["dropped"]) + ".")
        if rd["unread"]:
            st.caption("Not read: " + " · ".join(f"“{u}”" for u in rd["unread"][:4]))
        checks = rd["checks"]
        passed = sum(ok for _, ok, _ in checks)
        with st.expander(f"Quality checks: {passed} of {len(checks)} passed · Read by AI, checked by code"):
            for name, ok, detail in checks:
                st.markdown(f"{'✅' if ok else '❌'} **{name}:** {detail}")
            st.caption(f"Read by a small model trained inside this app ([code]({READER_LINK})): no API key, nothing "
                       "leaves this page. Wrong? Tap the right answer on the card below.")


# ================================================================== one card
def ask(label: str, options: list, widget_key: str, item: str):
    st.pills(label, options, key=widget_key)


def refine(i: care.Item, booked_key: str | None):
    """The one or two quick questions that change this item's date, asked on its own card."""
    if i.key in DATED:
        if i.key == booked_key:
            st.caption("Last done: this month (the job you just had).")
        else:
            ask("Last done?", list(QUICK_WHEN), f"w_{i.key}", i.key)
    if i.key == "geyser":
        ask("White marks on taps (hard water)?", ["Yes", "No", "Don't know"], "hard", i.key)
    elif i.key == "sofa":
        ask("Pets or small kids at home?", ["Pets", "Small kids", "Neither"], "sofa_who", i.key)
    elif i.key == "chimney":
        ask("Lots of frying?", ["Yes", "No"], "fried_p", i.key)
    elif i.key == "deep_clean":
        ask("How often do you like one?", list(RHYTHMS) + [CUSTOM], "rhythm", i.key)
        if st.session_state.get("rhythm") == CUSTOM:
            # Starts empty: a number the customer didn't pick would be a guess (and would make a date).
            kw = {} if "rhythm_months_w" in st.session_state else {"value": st.session_state.get("rhythm_months")}
            st.number_input("Every how many months?", min_value=1, max_value=24, step=1, key="rhythm_months_w",
                            placeholder="Pick 1 to 24", on_change=keep_months, **kw)
    elif i.key == "pest":
        if booked_key == "pest":
            st.caption("Last treatment: this month (the job you just had).")
        else:
            ask("Seen pests this month?", ["Yes", "No"], "pests_p", i.key)
            if st.session_state.get("pests_p") == "Yes":
                ask("Last treatment?", list(QUICK_WHEN), "w_pest", i.key)
    elif i.key == "tank":
        ask("Your home is", ["Rented", "Owned"], "owned_p", i.key)
    elif i.key == "salon":
        ask("How often do you like a salon visit?", list(SALON_RHYTHMS), "salon_rhythm", i.key)


def card(i: care.Item, booked_key: str | None, pinned: bool = False):
    dismissed = i.key in st.session_state.get("dismissed", set())
    with st.container(border=True):
        if pinned:
            when = f" · next one by {nice(i.due)}" if i.due and i.due > TODAY else ""
            st.markdown(f"**{i.title}**{pill('✓ Just done')}<span class='src'>{when}</span>", unsafe_allow_html=True)
            why = i.why
            if i.key == "deep_clean" and not i.due and i.status == care.NOT_SURE:
                why = "Done this month. Tap how often you like one to get a date for the next."
            st.markdown(why)
        else:
            when = (f" · by {nice(i.due)}" if i.due and i.status in (care.DUE_SOON, care.LATER) else
                    f" · check before {nice(i.due)}" if i.due and i.status == care.NOT_SURE else "")
            st.markdown(f"**{i.title}**{pill(i.status)}<span class='src'>{when}</span>", unsafe_allow_html=True)
            st.markdown(i.why)
            if i.signs:
                st.markdown("Signs to check: " + "; ".join(lc_first(x) for x in i.signs) + ".")
        if i.who == "A professional":
            section = coverage.section(i.key)
            if section:
                st.caption(f"On Urban Company: {section}")
        else:
            st.caption(f"Who: {i.who}")
        refine(i, booked_key)
        link = gcal_link(i, pinned) if not dismissed else None
        cols = iter(st.columns([1, 1, 2]))
        if link:
            next(cols).button("Remind me", key=f"rm_{i.key}", on_click=toggle_remind, args=(i,), width="stretch",
                              type="primary" if i.key in st.session_state.get("remind_open", set()) else "secondary")
        if dismissed:
            st.caption("You marked this not needed.")
            next(cols).button("Undo", key=f"undo_{i.key}", on_click=undismiss, args=(i.key,), width="stretch")
        elif i.status in (care.DUE_NOW, care.DUE_SOON, care.NOT_SURE, care.LATER) and not pinned:
            next(cols).button("Not needed", key=f"nn_{i.key}", on_click=dismiss, args=(i.key,), width="stretch")
        if link and i.key in st.session_state.get("remind_open", set()):
            when = reminder_date(i, pinned)
            st.caption(f"Add a reminder for {nice(when)} to your own calendar. Nothing is booked or sent.")
            c1, c2, _ = st.columns([1, 1, 2])
            c1.link_button("Google Calendar", link, width="stretch")
            c2.download_button("Apple / Outlook", ics.build([i], TODAY, pairs=[(when, i)]),
                               file_name=f"my-home-{i.key}.ics", mime="text/calendar", key=f"ics_{i.key}",
                               width="stretch")
        if i.checklist_key in care.CHECKLIST or i.source[0]:
            with st.expander("What a good job includes · source"):
                for line in care.CHECKLIST.get(i.checklist_key or "", []):
                    st.markdown(f"- {line}")
                if i.source[1]:
                    st.markdown(f"<span class='src'>Source: <a href='{i.source[1]}' target='_blank'>{i.source[0]}</a>"
                                "</span>", unsafe_allow_html=True)
                elif i.source[0]:
                    st.markdown(f"<span class='src'>Source: {i.source[0]}</span>", unsafe_allow_html=True)


# ================================================================== header
st.info("**A prototype made for a product course**, not by or for Urban Company. **It never books** a job, "
        "contacts anyone or shows prices. Care intervals come from public maker and care "
        "guides, and your answers stay in this browser tab.")
st.title("My Home")
st.caption("What a customer sees right after an Urban Company job: when that job is next due, the three things their "
           "home needs in the next 90 days and why, and a reminder in their own calendar, without pushing anything "
           "they don't need.")
try_tab, about_tab = st.tabs(["Try it", "How it works and how it's checked"])

s = st.session_state
if "start" not in s:                    # first visit: the research scenario, so the whole flow works in one tap
    s["start"] = SCENARIO
    use_scenario()

# ================================================================== try it
with try_tab:
    st.info("**How to try it**\n\n"
            "1. **Pick the job just done:** use the example home from the survey, or switch to **My own home**.\n"
            "2. **Say what's in your home:** tap your appliances, or describe your home in your own words "
            "(English or Hinglish).\n"
            "3. **Tap Show what's due next.**\n"
            "4. **Read why each one is due,** tap one answer on a card to sharpen its date, then tap **Remind me** or "
            "**Not needed**. Nothing is booked.")

    # ---------------------------------------------------------- 1. the job just done
    st.header("1. The job just done")
    st.radio("Whose home?", [SCENARIO, OWN], key="start", horizontal=True, on_change=change_start)
    if s["start"] == SCENARIO:
        st.markdown(f"**Scenario:** {STORY['title']}")
        st.caption(f"Story: {STORY['story']} Built from our research: cleaning is the most common job in the posts we "
                   "analysed and in our survey, Delhi NCR the most-mentioned area in both, and 5 of 8 customers we "
                   "surveyed didn't know what was due next. (A composite, not one real customer.)")
    else:
        c1, c2 = st.columns(2)
        c1.selectbox("Your Urban Company job", list(JOBS), key="job_w",
                     index=list(JOBS).index("Bathroom or kitchen cleaning"))
        c2.selectbox("City", list(CITIES), key="city_w", index=list(CITIES).index("Pune"))
    job, city = job_and_city()
    booked_key = JOBS[job]
    with st.container(border=True):
        st.markdown(f"**✓ {job}** · {city} · done today")
        st.caption("In the Urban Company app this comes from your booking, so there's nothing to type.")

    # ---------------------------------------------------------- 2. what's in the home
    st.header("2. What's in your home")
    kit = st.pills("Tap what you have", list(KIT), selection_mode="multi", key="kit") or []
    st.text_area("Or describe your home in your own words", key="desc", height=100,
                 placeholder="e.g. AC serviced last March, RO filter 6 mahine pehle badla, geyser ka pata nahi, "
                             "we have a dog, flat is rented")
    st.caption("No dates needed. Anything you don't say shows as **Not sure**, and you can answer it on its card.")
    st.button("Show what's due next", type="primary", on_click=show_list)
    show_reading()

    # ---------------------------------------------------------- 3. what's due next
    if s.get("shown"):
        home = build_home(city, booked_key, kit)
        items = care.care_list(home, TODAY)
        by_key = {i.key: i for i in items}
        dismissed = s.setdefault("dismissed", set())

        pinned = by_key.get(booked_key) if booked_key else None
        if booked_key == "salon" and pinned is None:
            pinned = care.Item("salon", care.TITLES["salon"], care.NOT_SURE, "Done this month. Tap how often you "
                               "like a visit to get a date for the next one.", source=care.SOURCES["own"],
                               checklist_key="salon")

        # The top cards are picked once (on Show, a new reading, or a change of job, city or appliances) and then
        # stay put while the customer answers card questions, so a card doesn't jump away under their finger.
        sig = (job, city, tuple(kit), s.get("read_id", 0))
        if s.get("order_sig") != sig:
            s["order"], s["order_sig"] = [], sig
        order = [k for k in s["order"] if k in by_key]
        for i in items:
            if len([k for k in order if k not in dismissed]) >= 3:
                break
            if (i.key not in order and i.key not in dismissed and i is not pinned
                    and i.status in (care.DUE_NOW, care.DUE_SOON, care.NOT_SURE)):
                order.append(i.key)
        s["order"] = order
        top = [by_key[k] for k in order if k not in dismissed][:3]
        rest = [i for i in items if i not in top and i is not pinned]

        st.header("3. What's due next")
        status_now = [care.NOT_NEEDED if i.key in dismissed else i.status for i in items if i is not pinned]
        with st.container(border=True):
            st.markdown(f"**Your home in {city}** · as of {nice(TODAY)}")
            c1, c2, c3 = st.columns(3)
            c1.metric("Due in the next 90 days", sum(x in DUE for x in status_now))
            c2.metric("Not sure: check the signs", sum(x == care.NOT_SURE for x in status_now))
            c3.metric("Nothing to book now", sum(x in NOTHING for x in status_now))
            st.caption("Everything in your home apart from the job just done. Every date comes from your answers "
                       "and a public care guide; anything we don't know says Not sure, never Due.")

        st.markdown("**After this job**")
        if pinned:
            card(pinned, booked_key, pinned=True)
        else:
            st.caption("Repairs like this one don't come round on a schedule, so there's no next date for this job. "
                       "Here's what the rest of your home needs.")

        if top:
            st.markdown("**" + {1: "Your next one", 2: "Your next 2"}.get(len(top), "Your next 3") + "**")
            for i in top:
                card(i, booked_key)
        elif not kit:
            st.info("Tap what's in your home in step 2, or describe it, to see what else it needs.")
        else:
            st.success("Nothing else needs doing in the next 90 days. That's a fine answer: you don't need to book "
                       "anything.")
        with st.expander(f"Everything else ({len(rest)})"):
            for i in rest:
                card(i, booked_key)
        rem = ics.reminders(items, TODAY)
        if rem:
            st.download_button(f"Add all {len(rem)} reminders to your calendar (.ics)", ics.build(items, TODAY),
                               file_name="my-home.ics", mime="text/calendar")


# ================================================================== how it works and how it's checked
with about_tab:
    st.subheader("What My Home does")
    st.markdown(
        "Most Urban Company jobs go fine, yet many customers don't book again within 90 days, because **nothing "
        "links a good job to the next need**. In public posts that say where people went when the next need came "
        "up, only 38% went back to Urban Company (24 of 64), and 42% of stated triggers were a breakdown. In our "
        "screener survey, 5 of 8 Urban Company customers didn't know when their next AC service, deep clean or pest "
        f"control was due. Evidence: the [discovery engine]({ENGINE_LINK}).\n\n"
        "This screen sits right after a job is done:\n\n"
        "1. **The job just done:** when it's next due, with a reminder. In the real app this comes from the booking.\n"
        "2. **What's in your home:** a few taps, or the customer's own words, read by AI.\n"
        "3. **What's due next:** the three things the home needs in the next 90 days, each with the reason, the "
        "signs to check and a public source. Anything unknown says *Not sure*, never *Due*.\n"
        "4. **The customer decides:** *Remind me* adds it to their own calendar; *Not needed* hides it.\n\n"
        "It never books, messages anyone, shows prices or offers, or scrapes Urban Company (service names were read "
        "by hand from its public website). Pest control shows only if pests were seen; deep "
        "cleans and salon visits follow the customer's own rhythm; water-tank cleaning in a rented home points to "
        "the landlord.")

    st.subheader("What the AI does, and what it doesn't")
    st.markdown(
        "Taps ask everyone the same questions, but people describe a home the way they talk: *\"AC serviced last "
        "March, RO filter 6 mahine pehle badla, we have a dog\"*. The AI reads those words, spelling slips and "
        "Hinglish included, fills in the same taps and card answers, and shows the exact words each answer came "
        "from. Code works out every date; the AI only turns words into answers, and code checks every answer "
        "before it's used. If the AI can't read something, that card stays on *Not sure* and asks: a miss costs "
        "one tap, never a wrong date. It's a small model trained inside the app when it starts (TF-IDF over words "
        "and letter groups, then logistic regression), so it needs no API key and nothing leaves the page.")

    st.markdown("**Quality checks on every answer**")
    st.markdown(
        "- **Allowed answers only:** the AI can only give an answer the card itself offers; anything else is "
        "dropped.\n"
        "- **Word for word:** every answer must quote the customer's own words, shown under *What I read*.\n"
        "- **One answer per thing:** two different answers for the same thing cancel out, and the card asks.\n"
        "- **Dates stay with their thing:** a date counts only for the thing named next to it, and never for "
        "something the customer says they don't have.\n"
        "- **The booking wins:** the job just done is always this month, whatever the text says.\n"
        "- **No date, no Due:** an unknown date says *Not sure* with signs to check, and every interval matches "
        "the public source it cites.\n\n"
        "The first five are gates inside the reader, and code checks every reading again before it's used (shown "
        "under *What I read* as \"Quality checks: 6 of 6 passed\"). The last is how the care list is written: "
        "plain rules, no AI, so every date can be checked line by line.")

    blind = load_json("report_describe_blind.json")
    ho, me = blind.get("held_out", {}), blind.get("messy", {})
    st.markdown(f"**Test of the reader in this app:** {ho.get('right', '–')} of {ho.get('expected', '–')} answers right "
                f"on descriptions it never saw, {me.get('right', '–')} of {me.get('expected', '–')} with spelling slips. "
                "The expected answers were written in advance, so this was a blind test.")

    st.subheader("Golden set results")
    gold = golden_set()
    if not gold.empty:
        for col in ("pass", "right_behaviour", "all_checks"):
            gold[col] = gold[col].astype(str).eq("True")
        g1, g2, g3 = st.columns(3)
        g1.metric("Relevance and speaker right", f"{int(gold['pass'].sum())} of {len(gold)}")
        g2.metric("Nothing made up", f"{int(gold['right_behaviour'].sum())} of {len(gold)}")
        g3.metric("Every answer right", f"{int(gold['all_checks'].sum())} of {len(gold)}")
        st.caption(f"Answers by: AI ({gold['model'].iloc[0]}) with the discovery engine's labelling prompt · labels: "
                   "drafted by Claude, checked and agreed by me")
        st.dataframe(gold[["id", "post", "expected", "got", "pass", "note"]], hide_index=True, width="stretch",
                     height=738, column_config={"id": st.column_config.TextColumn("id", width=50),
                                                "post": st.column_config.TextColumn("post", width="large"),
                                                "expected": st.column_config.TextColumn("expected", width=170),
                                                "got": st.column_config.TextColumn("got", width=170),
                                                "pass": st.column_config.CheckboxColumn("pass", width=50),
                                                "note": st.column_config.TextColumn("note", width=260)})

    with st.expander("Where the dates come from"):
        for name, url in {v[0]: v[1] for v in care.SOURCES.values() if v[1]}.items():
            st.markdown(f"- [{name}]({url})")

    st.subheader("Status")
    try:
        reader.model()
        ready = "AI reader: ready (trained in this app when it starts, no API key)"
    except Exception:  # noqa: BLE001  (taps still work without the reader)
        ready = "AI reader: not available right now, so taps only"
    st.caption(f"{ready} · Code: [{CODE_LINK}]({CODE_LINK}) · [AI evidence log]({LOG_LINK}) · "
               f"[Discovery engine]({ENGINE_LINK})")
