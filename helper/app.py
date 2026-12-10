"""What's due next — a customer-side helper for Urban Company customers (course prototype).

After a booking, nothing tells a customer what their home needs next. This helper does, from what the
customer tells it and public care guidance. It never books, never contacts anyone and never shows prices.
Start it with:  streamlit run helper/app.py
"""
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from core import care, coverage, ics, tools  # noqa: E402
from core.home import CITIES, RHYTHMS, SALON_RHYTHMS, Home, nice  # noqa: E402

CODE_LINK = "https://github.com/aalpha00007-ui/uc-my-home/tree/main/helper"
ENGINE_LINK = "https://uc-discovery.streamlit.app"
IST = timezone(timedelta(hours=5, minutes=30))
TODAY = datetime.now(IST).date()
PILL = {care.DUE_NOW: ("#1e3a8a", "#dbeafe"), care.DUE_SOON: ("#1e3a8a", "#eef4ff"),
        care.NOT_SURE: ("#7c2d12", "#fff1e6"), care.LATER: ("#374151", "#f3f4f6"),
        care.HABIT: ("#374151", "#f3f4f6"), care.NOT_NEEDED: ("#065f46", "#e7f6ef"),
        care.ASK_OTHERS: ("#374151", "#f3f4f6")}
LAST_BOOKINGS = {"AC service or repair": "ac", "Water purifier (RO) service": "ro", "Geyser service": "geyser",
                 "Bathroom or kitchen cleaning": "deep_clean", "Full home cleaning": "deep_clean",
                 "Sofa or mattress cleaning": "sofa", "Pest control": "pest", "Chimney cleaning": "chimney",
                 "Salon or spa at home": "salon", "Plumber, electrician or carpenter": None, "Something else": None}

st.set_page_config(page_title="What's due next · Urban Company prototype", page_icon="🏠", layout="centered")
st.markdown(
    "<style>div.block-container{padding-top:2rem}"
    ".pill{display:inline-block;padding:2px 10px;border-radius:999px;font-size:.8rem;font-weight:600;margin-left:6px}"
    ".src{font-size:.8rem;opacity:.75}</style>", unsafe_allow_html=True)


# ================================================================== small helpers
def note(step: str, **info):
    """A running record of the test session, for user-testing write-ups. Stays in this browser session."""
    st.session_state.setdefault("notes", []).append({"at": datetime.now(IST).strftime("%H:%M:%S"), "step": step, **info})


def pill(status: str) -> str:
    fg, bg = PILL[status]
    return f"<span class='pill' style='color:{fg};background:{bg}'>{status}</span>"


CUSTOM = "Custom"
KIT = {"AC": "ac", "Water purifier": "ro", "Geyser": "geyser", "Kitchen chimney": "chimney", "Fabric sofa": "sofa"}
# One-tap answers to "when was it last done?", mapped onto the answers the care rules already understand.
QUICK_WHEN = {"This month": "This month", "~3 months": "3 months ago", "~6 months": "6 months ago",
              "~1 year": "About a year ago", "Over a year": "More than a year ago",
              "Don't know": "Never, or I don't remember"}
DATED = ["ac", "ro", "geyser", "chimney", "sofa", "deep_clean"]
DEFAULTS = {"job": "Bathroom or kitchen cleaning", "city": "Pune", "kit": ["AC", "Water purifier", "Geyser"],
            "rhythm": "Every 4 months", "rhythm_months": 5, "owned_p": "Rented"}


def build_home(city: str, booked_key: str | None, kit: list) -> Home:
    """The home from the few taps the customer made. Anything not tapped stays unknown, so it shows as Not sure."""
    s = st.session_state
    have = {KIT[k] for k in kit} | ({booked_key} if booked_key in KIT.values() else set())
    last = {}
    for key in DATED + ["pest", "salon"]:
        last[key] = QUICK_WHEN.get(s.get(f"w_{key}") or "", "Never, or I don't remember")
    if booked_key:
        last[booked_key] = "This month"
    who = s.get("sofa_who")
    rhythm = s.get("rhythm") or "Every 4 months"
    if rhythm == CUSTOM:
        n = int(s.get("rhythm_months") or 5)
        rhythm = f"Every {n} month" + ("" if n == 1 else "s")
    return Home(city=city, owned=s.get("owned_p") == "Owned",
                household="Family with kids" if who == "Small kids" else "With flatmates",
                acs=1 if "ac" in have else 0, has_ro="ro" in have, has_geyser="geyser" in have,
                has_chimney="chimney" in have, has_fabric_sofa="sofa" in have, has_pets=who == "Pets",
                pests_seen=s.get("pests_p") == "Yes", hard_water=s.get("hard") or "Don't know",
                cooks_fried=s.get("fried_p") == "Yes" and "chimney" in have,
                deep_clean_rhythm=rhythm,
                salon_rhythm=s.get("salon_rhythm") or "No fixed gap", last=last)


def gcal_link(i: care.Item) -> str | None:
    """A Google Calendar 'add event' link for one item. It opens the customer's own calendar; nothing is sent."""
    rem = ics.reminders([i], TODAY)
    if not rem:
        return None
    when = rem[0][0]
    details = (f"{i.why}\n\nA reminder you set yourself in What's due next (a course prototype). Nothing was booked.")
    return ("https://calendar.google.com/calendar/render?action=TEMPLATE"
            f"&text={quote('What\'s due next: ' + i.title)}&dates={when:%Y%m%d}/{when + timedelta(days=1):%Y%m%d}"
            f"&details={quote(details)}")


def dismiss(key: str):
    st.session_state.setdefault("dismissed", set()).add(key)
    note("marked not needed", item=key)


def undismiss(key: str):
    st.session_state.setdefault("dismissed", set()).discard(key)


def refine(i: care.Item, booked_key: str | None):
    """The one or two quick questions that change this item's date, asked on its own card."""
    if i.key in DATED:
        if i.key == booked_key:
            st.caption("Last done: this month (the job you just had).")
        else:
            st.pills("Last done?", list(QUICK_WHEN), key=f"w_{i.key}")
    if i.key == "geyser":
        st.pills("White marks on taps (hard water)?", ["Yes", "No", "Don't know"], key="hard")
    elif i.key == "sofa":
        st.pills("Pets or small kids at home?", ["Pets", "Small kids", "Neither"], key="sofa_who")
    elif i.key == "chimney":
        st.pills("Lots of frying?", ["Yes", "No"], key="fried_p")
    elif i.key == "deep_clean":
        st.pills("How often do you like one?", list(RHYTHMS) + [CUSTOM], key="rhythm")
        if st.session_state.get("rhythm") == CUSTOM:
            st.number_input("Every how many months?", min_value=1, max_value=24, step=1, key="rhythm_months")
    elif i.key == "pest":
        st.pills("Seen pests this month?", ["Yes", "No"], key="pests_p")
        if st.session_state.get("pests_p") == "Yes":
            st.pills("Last treatment?", list(QUICK_WHEN), key="w_pest")
    elif i.key == "tank":
        st.pills("Your home is", ["Rented", "Owned"], key="owned_p")


def card(i: care.Item, booked_key: str | None):
    dismissed = i.key in st.session_state.get("dismissed", set())
    with st.container(border=True):
        when = f" · by {nice(i.due)}" if i.due and i.status in (care.DUE_SOON, care.LATER) else ""
        st.markdown(f"**{i.title}**{pill(i.status)}<span class='src'>{when}</span>", unsafe_allow_html=True)
        st.markdown(i.why)
        if i.signs:
            st.markdown("Signs to check: " + "; ".join(tools.lc_first(s) for s in i.signs) + ".")
        if i.who == "A professional":
            section = coverage.find(i.title)[1]
            if section:
                st.caption(f"On Urban Company: {section}")
        else:
            st.caption(f"Who: {i.who}")
        refine(i, booked_key)
        link = gcal_link(i) if not dismissed else None
        cols = iter(st.columns([1, 1, 2]))
        if link:
            next(cols).link_button("Remind me", link, width="stretch")
        if dismissed:
            st.caption("You marked this not needed.")
            next(cols).button("Undo", key=f"undo_{i.key}", on_click=undismiss, args=(i.key,), width="stretch")
        elif i.status in (care.DUE_NOW, care.DUE_SOON, care.NOT_SURE, care.LATER):
            next(cols).button("Not needed", key=f"nn_{i.key}", on_click=dismiss, args=(i.key,), width="stretch")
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
st.info("**Course project prototype.** Built for a product management course; not linked to Urban Company. "
        "It never books, cancels or contacts anyone, never shows prices, and your answers stay in this browser "
        "session.")
st.title("What's due next")
st.caption("A job just got done. Tap what's in your home to see what it needs in the next 90 days, and why.")
try_tab, about_tab = st.tabs(["Try the prototype", "Behind the prototype"])

# ================================================================== try the prototype
with try_tab:
    for k, v in DEFAULTS.items():
        st.session_state.setdefault(k, v)
    st.session_state.setdefault("t0", time.time())

    # ---------------------------------------------------------- 1. the job just done, and what's in the home
    with st.container(border=True):
        st.markdown("**✓ Just done**")
        c1, c2 = st.columns(2)
        job = c1.selectbox("Your Urban Company job", list(LAST_BOOKINGS), key="job")
        city = c2.selectbox("City", list(CITIES), key="city")
        st.caption("In the Urban Company app these come from your booking, so there's nothing to type.")
        booked_key = LAST_BOOKINGS[job]
        if booked_key == "salon":
            st.pills("How often do you like a salon visit? (optional)", list(SALON_RHYTHMS), key="salon_rhythm")

    st.markdown("**What's in your home?**")
    kit = st.pills("What's in your home?", list(KIT), selection_mode="multi", key="kit",
                   label_visibility="collapsed") or []
    if st.button("Show my next 90 days", type="primary"):
        st.session_state["shown"] = True
        note("showed the care list", job=job, city=city, appliances=", ".join(kit),
             seconds_from_start=round(time.time() - st.session_state["t0"]))
    st.caption("No dates needed. Every item you don't know says **Not sure**; tap a date on any card to sharpen it.")

    home = build_home(city, booked_key, kit)

    if st.session_state.get("shown"):
        items = care.care_list(home, TODAY)
        dismissed = st.session_state.setdefault("dismissed", set())
        open_items = [i for i in items if i.key not in dismissed]
        top = [i for i in open_items if i.status in (care.DUE_NOW, care.DUE_SOON, care.NOT_SURE)][:3]
        rest = [i for i in items if i not in top]

        st.subheader("Your next 3")
        if not top:
            st.success("Nothing needs doing in the next 90 days. That's a fine answer: you don't need to book anything.")
        for i in top:
            card(i, booked_key)
        with st.expander(f"Everything else ({len(rest)})"):
            for i in rest:
                card(i, booked_key)
            rem = ics.reminders(items, TODAY)
            if rem and st.download_button("Download all reminders (.ics)", ics.build(items, TODAY),
                                          file_name="whats-due-next.ics", mime="text/calendar"):
                note("downloaded reminders", count=len(rem))

# ================================================================== behind the prototype
with about_tab:
    st.subheader("The problem it solves")
    st.markdown(
        "The goal is more customers booking another service within 90 days. Most of them had a fine job. They "
        "don't come back because **nothing links a good job to the next need**:\n\n"
        "- When a need comes up, people go wherever is at hand: in public posts that say where they went, only "
        "38% went back to Urban Company (24 of 64).\n"
        "- The next need usually arrives as a breakdown (42% of stated triggers), so it's urgent and local.\n"
        "- In our survey, 5 of 8 recent customers didn't know when their next AC service, deep clean or pest "
        "control was due, and both who didn't book again said they 'wait until something goes wrong'.\n\n"
        f"Evidence: the [discovery engine]({ENGINE_LINK}) and a screener survey of 11 people (8 Urban Company "
        "customers).")
    st.markdown(
        "**What it does instead:** after a job, the customer taps what's in their home (the job and city come from "
        "the booking) and sees the three things their home needs next, each with a reason. Anything they don't know "
        "says Not sure; one tap on a card sharpens the date, and the customer can set their own rhythm for deep cleans. "
        "It says plainly what isn't needed and adds a reminder to the customer's own calendar.")

    st.subheader("What it never does")
    st.markdown("| Rule from the brief | How the prototype keeps it |\n|---|---|\n"
                "| Works from the customer's side | Uses only what the customer types and public care guidance |\n"
                "| No booking, messaging or account actions | No booking or contact buttons; the calendar file stays "
                "with the customer |\n"
                "| No discounts, offers or price changes | Shows no prices or offers |\n"
                "| Doesn't scrape Urban Company | Service names were read by hand from the public website on "
                f"{coverage.CHECKED} |\n"
                "| Doesn't push services people don't need | 'Not sure' instead of 'Due' when dates are unknown; pest "
                "control only if pests are seen; 'Not needed' shown openly |")

    st.subheader("Where the dates come from")
    for name, url in {v[0]: v[1] for v in care.SOURCES.values() if v[1]}.items():
        st.markdown(f"- [{name}]({url})")
    st.caption(f"Code: [{CODE_LINK}]({CODE_LINK}).")

    st.subheader("Test notes (for user testing)")
    st.caption("A running record of this session: when the list was shown, how many seconds it took from opening "
               "the app, cards marked not needed and custom rhythms. It stays in this browser session.")
    done = st.radio("Could you finish the task?", ["Yes", "Partly", "No"], horizontal=True, key="t_done")
    surprise = st.text_input("Anything surprising or confusing?", key="t_note")
    if st.button("Save note"):
        note("tester note", finished=done, comment=surprise)
        st.toast("Saved in this session.")
    notes = pd.DataFrame(st.session_state.get("notes", []))
    if not notes.empty:
        st.dataframe(notes, hide_index=True, width="stretch")
        st.download_button("Download test notes (.csv)", notes.to_csv(index=False), "test-notes.csv", "text/csv")
