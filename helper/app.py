"""My Home — a customer-side helper for Urban Company customers (course prototype).

After a booking, nothing tells a customer what their home needs next. This helper does, from what the
customer tells it and public care guidance. It never books, never contacts anyone and never shows prices.
Start it with:  streamlit run helper/app.py
"""
import json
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

from core import care, coverage, ics, problems, router, tools  # noqa: E402
from core.home import CITIES, RHYTHMS, SALON_RHYTHMS, Home, nice  # noqa: E402
from core.llm import Gemini  # noqa: E402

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
EXAMPLES = ["geyser garam nahi kar raha", "Does UC clean water tanks?", "I can smell gas in the kitchen"]

st.set_page_config(page_title="My Home · Urban Company prototype", page_icon="🏠", layout="centered")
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


@st.cache_resource
def _gemini_for(key: str):
    return Gemini(key=key)


def gemini_client():
    """One client per key, so adding or changing the key in Secrets takes effect without a restart."""
    from core.llm import _secret
    return _gemini_for(_secret("GEMINI_API_KEY"))


@st.cache_resource
def models_ready():
    router.model()
    problems.match("warm up")
    return True


KIT = {"AC": "ac", "Water purifier": "ro", "Geyser": "geyser", "Kitchen chimney": "chimney", "Fabric sofa": "sofa"}
# One-tap answers to "when was it last done?", mapped onto the answers the care rules already understand.
QUICK_WHEN = {"This month": "This month", "~3 months": "3 months ago", "~6 months": "6 months ago",
              "~1 year": "About a year ago", "Over a year": "More than a year ago",
              "Don't know": "Never, or I don't remember"}
DATED = ["ac", "ro", "geyser", "chimney", "sofa", "deep_clean"]
DEFAULTS = {"job": "Bathroom or kitchen cleaning", "city": "Pune", "kit": ["AC", "Water purifier", "Geyser"],
            "rhythm": "Every 4 months", "owned_p": "Rented"}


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
    return Home(city=city, owned=s.get("owned_p") == "Owned",
                household="Family with kids" if who == "Small kids" else "With flatmates",
                acs=1 if "ac" in have else 0, has_ro="ro" in have, has_geyser="geyser" in have,
                has_chimney="chimney" in have, has_fabric_sofa="sofa" in have, has_pets=who == "Pets",
                pests_seen=s.get("pests_p") == "Yes", hard_water=s.get("hard") or "Don't know",
                cooks_fried=s.get("fried_p") == "Yes" and "chimney" in have,
                deep_clean_rhythm=s.get("rhythm") or "Every 4 months",
                salon_rhythm=s.get("salon_rhythm") or "No fixed gap", last=last)


def gcal_link(i: care.Item) -> str | None:
    """A Google Calendar 'add event' link for one item. It opens the customer's own calendar; nothing is sent."""
    rem = ics.reminders([i], TODAY)
    if not rem:
        return None
    when = rem[0][0]
    details = (f"{i.why}\n\nA reminder you set yourself in My Home (a course prototype). Nothing was booked.")
    return ("https://calendar.google.com/calendar/render?action=TEMPLATE"
            f"&text={quote('My Home: ' + i.title)}&dates={when:%Y%m%d}/{when + timedelta(days=1):%Y%m%d}"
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
        st.pills("How often do you like one?", list(RHYTHMS), key="rhythm")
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


def queue_question(q: str):
    """Button callback: put a question in the box and ask it on this run."""
    st.session_state["ask_text"] = q
    st.session_state["run_ask"] = True


def render_answer(ans: tools.Answer, decision: router.Decision | None):
    with st.container(border=True):
        st.markdown(f"**{ans.title}**")
        for line in ans.lines:
            st.markdown(line)
        if ans.based_on:
            st.caption(f"Based on: {ans.based_on}")
        if decision is not None:
            by = decision.by if decision.by.startswith("Gemini") else f"the {decision.by}"
            st.caption(f"Tool: {router.TOOLS[ans.tool]} · chosen by {by} · {decision.reason}")
    for i, q in enumerate(ans.follow_up):
        st.button(q, key=f"follow_{len(st.session_state.get('log', []))}_{i}", on_click=queue_question, args=(q,))



def _compare_rows(rep: dict, model_note: str) -> pd.DataFrame:
    rows = []
    ts = rep.get("test_set", "held_out")
    for key, label in ((f"{ts}_trained_model", "Trained model"), (f"{ts}_gemini", f"Gemini ({model_note})")):
        r = rep[key]
        rows.append({"Router": label, "Right tool": f"{r['right_tool']}/{r['messages']}",
                     "Safety caught": f"{r['safety_caught']}/{r['safety_cases']}",
                     "Right problem": f"{r['right_problem']}/{r['problem_cases']}",
                     "Pushed to a pro when not needed": f"{r['nudged_to_pro']}/{r['no_pro_needed_cases']}",
                     "Asked instead of guessing": r["asked_instead_of_guessing"]})
    return pd.DataFrame(rows)


def _show_comparison(rep: dict):
    g = rep[f"{rep.get('test_set', 'held_out')}_gemini"]
    models = ", ".join(g.get("gemini_models") or {}) or "no reply"
    st.dataframe(_compare_rows(rep, models), hide_index=True, width="stretch")
    note = (f"Run on {rep['run_on']}. Gemini chose the tool for {g['decided_by_gemini']} of {g['messages']} "
            f"questions; rules handled {g['decided_by_rules']} (safety and scope)")
    if g["fell_back_to_trained_model"]:
        n = g["fell_back_to_trained_model"]
        note += f"; Gemini failed on {n}, so the trained model answered " + ("it" if n == 1 else "those")
    if g.get("gemini_avg_seconds"):
        note += f". Average Gemini reply: {g['gemini_avg_seconds']} s"
    st.caption(note + "." + (" " + rep["note"] if rep.get("note") else ""))
    if g["misses"]:
        with st.expander(f"Where Gemini went wrong ({len(g['misses'])})"):
            st.dataframe(pd.DataFrame(g["misses"]), hide_index=True, width="stretch")


def gemini_vs_trained_model():
    st.subheader("Gemini vs the trained model, on the same questions")
    saved = [("Held-out (20, English)", "report_gemini.json"),
             ("Hinglish (20), blind run before the rule fix", "report_gemini_hinglish_blind.json"),
             ("Hinglish (20), after the rule fix", "report_gemini_hinglish.json")]
    saved = [(label, os.path.join(APP_DIR, "eval", name)) for label, name in saved]
    sys.path.insert(0, os.path.join(APP_DIR, "eval"))
    import run_eval  # noqa: PLC0415
    for label, path in saved:
        if os.path.exists(path):
            st.markdown(f"**{label}**")
            _show_comparison(json.load(open(path)))
    g = gemini_client()
    if not g.available:
        if not any(os.path.exists(p) for _, p in saved):
            st.caption("Needs a GEMINI_API_KEY in this app's Secrets.")
        return
    choice = st.selectbox("Run a test set with Gemini now", list(run_eval.SETS), format_func=run_eval.SETS.get,
                          key="gemini_eval_set")
    if st.button("Run it with Gemini (about 2 minutes)", key="run_gemini_eval"):
        bar = st.progress(0.0, text="Asking Gemini the questions...")
        rep = run_eval.gemini_report(
            g, pause=4.0, on_progress=lambda i, n: bar.progress(i / n, text=f"Question {i} of {n}"), test_set=choice)
        bar.empty()
        st.session_state["gemini_eval"] = rep
    if "gemini_eval" in st.session_state:
        rep = st.session_state["gemini_eval"]
        st.markdown(f"**This run ({run_eval.SETS[rep.get('test_set', 'held_out')]}):**")
        _show_comparison(rep)
        with st.expander("Raw result (JSON)"):
            st.code(json.dumps(rep, indent=2), language="json")
        st.download_button("Download this run (JSON)", json.dumps(rep, indent=2), "report_gemini.json",
                           "application/json", key="dl_gemini_eval")

def answer(text: str, home: Home, forced: str | None = None):
    llm = gemini_client()
    decision = router.decide(text, llm if llm.available else None) if forced is None else \
        router.Decision(forced, 1.0, "customer's choice", "picked after the helper asked")
    entry = {"at": datetime.now(IST).strftime("%H:%M:%S"), "message": text, "tool": decision.tool,
             "chosen by": decision.by, "confidence": round(decision.confidence, 2)}
    st.session_state.setdefault("log", []).append(entry)
    note("asked", message=text, tool=decision.tool, chosen_by=decision.by)
    st.session_state["last_decision"] = decision
    st.session_state["last_text"] = text
    st.session_state["last_answer"] = None if decision.unsure else tools.run(decision.tool, text, home, TODAY)


# ================================================================== header
st.info("**Course project prototype.** Built for a product management course; not linked to Urban Company. "
        "It never books, cancels or contacts anyone, never shows prices, and your answers stay in this browser "
        "session.")
st.title("My Home")
st.caption("A job just got done. Tap what's in your home to see what it needs in the next 90 days, and why. "
           "Ask about anything at home, any time.")
models_ready()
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
                                          file_name="my-home.ics", mime="text/calendar"):
                note("downloaded reminders", count=len(rem))

    # ---------------------------------------------------------- 2. ask, from the first screen
    st.subheader("Something wrong at home?")
    st.caption("Ask in English or Hinglish: something broken, a date, what a good job includes, or whether Urban "
               "Company does it. No profile needed.")
    ex = st.columns(len(EXAMPLES))
    for n, q in enumerate(EXAMPLES):
        ex[n].button(q, key=f"ex_{q}", width="stretch", on_click=queue_question, args=(q,))
    with st.form("ask_form", clear_on_submit=False, border=False):
        text = st.text_input("Your question", key="ask_text", placeholder="bathroom tap drips even when it's closed")
        sent = st.form_submit_button("Ask")
    if (sent or st.session_state.pop("run_ask", False)) and st.session_state.get("ask_text", "").strip():
        answer(st.session_state["ask_text"].strip(), home)

    decision = st.session_state.get("last_decision")
    if decision is not None:
        if decision.unsure:
            st.markdown("I'm not sure what you need. **Which is closest?**")
            opts = st.columns(len(router.ASKABLE))
            for n, tool in enumerate(router.ASKABLE):
                if opts[n].button(router.TOOLS[tool], key=f"pick_{tool}", width="stretch"):
                    answer(st.session_state["last_text"], home, forced=tool)
                    st.rerun()
        elif st.session_state.get("last_answer") is not None:
            render_answer(st.session_state["last_answer"], decision)
            f1, f2, _ = st.columns([1.4, 1.8, 2])
            if f1.button("👍 Right answer", key=f"up_{len(st.session_state['log'])}"):
                note("rated the answer", rating="right", tool=decision.tool)
                st.toast("Thanks, noted for the test.")
            if f2.button("👎 Not what I asked", key=f"down_{len(st.session_state['log'])}"):
                note("rated the answer", rating="wrong", tool=decision.tool)
                st.toast("Thanks, noted for the test.")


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
        "says Not sure; one tap on a card sharpens the date. It says plainly what isn't needed, answers questions "
        "about anything at home from the first screen, and adds a reminder to the customer's own calendar.")

    st.subheader("What it never does")
    st.markdown("| Rule from the brief | How the prototype keeps it |\n|---|---|\n"
                "| Works from the customer's side | Uses only what the customer types and public care guidance |\n"
                "| No booking, messaging or account actions | No booking or contact buttons; the calendar file stays "
                "with the customer |\n"
                "| No discounts, offers or price changes | Shows no prices or offers; price questions are declined |\n"
                "| Doesn't scrape Urban Company | Service names were read by hand from the public website on "
                f"{coverage.CHECKED} |\n"
                "| Doesn't push services people don't need | 'Not sure' instead of 'Due' when dates are unknown; pest "
                "control only if pests are seen; 'Not needed' shown openly |")

    st.subheader("How it chooses a tool")
    st.markdown("| Order | What decides | Goes to |\n|---|---|---|\n"
                "| 1 | Safety words (gas, sparks, shock, smoke): a rule, never a model | Safety first |\n"
                "| 2 | Booking, cancelling, refunds, prices, contacting a pro: a rule | Says it can't, and why |\n"
                f"| 3 | Gemini, when a key is set; otherwise, or if Gemini fails, a small text model trained on "
                f"{router.training_size()} example questions | "
                "Is a pro needed? · What's due · Good-job checklist · Does UC do this? |\n"
                "| 4 | Model unsure | Asks the customer which they meant |")
    st.caption("The text model trains inside the app in about a second, so it needs no API key. A second model "
               f"matches problems against {len(problems.PROBLEMS)} common ones, in English or Hinglish.")

    st.subheader("Is Gemini on?")
    g = gemini_client()
    if not g.available:
        st.markdown("**No.** No GEMINI_API_KEY in this app's Secrets, so the trained model picks every tool.")
    elif g.last_error:
        st.markdown(f"**Key found, but the last call failed:** {g.last_error}. The trained model answered instead.")
    elif g.last_model:
        st.markdown(f"**Yes.** Gemini ({g.last_model}) picked the tool for the last question, in "
                    f"{g.last_seconds:.1f} s.")
    else:
        st.markdown("**Key found.** Ask a question in ③ and this line shows whether Gemini answered.")

    st.subheader("How well it chooses")
    report_path = os.path.join(APP_DIR, "eval", "report.json")
    if os.path.exists(report_path):
        rep = json.load(open(report_path))
        rows = []
        for name, label in (("tuning_set", "Used while building (50)"), ("held_out", "Held out, run once (20)"),
                            ("hinglish", "Hinglish (20), after the rule fix"),
                            ("hinglish_after_fix", "Hinglish written before the fix ran (8)")):
            if name not in rep:
                continue
            r = rep[name]
            rows.append({"Test set": label, "Right tool": f"{r['right_tool']}/{r['messages']}",
                         "Safety caught": f"{r['safety_caught']}/{r['safety_cases']}",
                         "Right problem": f"{r['right_problem']}/{r['problem_cases']}",
                         "Pushed to a pro when not needed": f"{r['nudged_to_pro']}/{r['no_pro_needed_cases']}"})
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        checks = rep["care_list_checks"]
        st.markdown(f"**Care-list checks where the honest answer is 'nothing to book':** "
                    f"{sum(c['passed'] for c in checks)}/{len(checks)} passed.")
        misses = rep["held_out"]["misses"]
        if misses:
            with st.expander(f"Where it went wrong on the held-out set ({len(misses)})"):
                st.dataframe(pd.DataFrame(misses), hide_index=True, width="stretch")
        fix = rep.get("after_fix_check")
        if fix:
            st.markdown(f"**New phrasings written after the matcher fix:** right problem {fix['right_problem']}/"
                        f"{fix['cases']}" + (" (missed: " + "; ".join(f"'{m['message']}'" for m in fix["misses"]) + ")"
                                             if fix["misses"] else "") + ".")
        for n in rep.get("notes", []):
            st.caption("Change after testing: " + n)
        st.caption("I wrote both test sets myself, so these are first checks, not proof. Real questions from user "
                   "tests are added to the held-out set after each round.")

    gemini_vs_trained_model()

    log = pd.DataFrame(st.session_state.get("log", []))
    st.subheader("Tool choices in this session")
    if log.empty:
        st.caption("Ask something in ③ to see how each question was routed.")
    else:
        st.dataframe(log, hide_index=True, width="stretch")

    st.subheader("Where the dates come from")
    for name, url in {v[0]: v[1] for v in care.SOURCES.values() if v[1]}.items():
        st.markdown(f"- [{name}]({url})")
    st.caption(f"Code: [{CODE_LINK}]({CODE_LINK}). With GEMINI_API_KEY in the app's secrets, Gemini routes "
               "questions and the trained model is the backup; the same safety and scope rules run first either way.")

    st.subheader("Test notes (for user testing)")
    st.caption("A running record of this session: when the list was shown, how many seconds it took from opening "
               "the app, cards marked not needed, questions asked and ratings. It stays in this browser session.")
    done = st.radio("Could you finish the task?", ["Yes", "Partly", "No"], horizontal=True, key="t_done")
    surprise = st.text_input("Anything surprising or confusing?", key="t_note")
    if st.button("Save note"):
        note("tester note", finished=done, comment=surprise)
        st.toast("Saved in this session.")
    notes = pd.DataFrame(st.session_state.get("notes", []))
    if not notes.empty:
        st.dataframe(notes, hide_index=True, width="stretch")
        st.download_button("Download test notes (.csv)", notes.to_csv(index=False), "test-notes.csv", "text/csv")
