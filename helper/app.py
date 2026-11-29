"""Next at home — a customer-side helper for Urban Company customers (course prototype).

After a booking, nothing tells a customer what their home needs next. This helper does, from what the
customer tells it and public care guidance. It never books, never contacts anyone and never shows prices.
Start it with:  streamlit run helper/app.py
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from core import care, coverage, ics, problems, router, tools  # noqa: E402
from core.home import CITIES, HOUSEHOLDS, LAST_DONE, RHYTHMS, SALON_RHYTHMS, Home, nice  # noqa: E402
from core.llm import Gemini  # noqa: E402

CODE_LINK = "https://github.com/aalpha00007-ui/uc-repeat-discovery/tree/main/helper"
ENGINE_LINK = "https://uc-repeat-booking-engine.streamlit.app"
IST = timezone(timedelta(hours=5, minutes=30))
TODAY = datetime.now(IST).date()
WHEN = list(LAST_DONE)
PILL = {care.DUE_NOW: ("#1e3a8a", "#dbeafe"), care.DUE_SOON: ("#1e3a8a", "#eef4ff"),
        care.NOT_SURE: ("#7c2d12", "#fff1e6"), care.LATER: ("#374151", "#f3f4f6"),
        care.HABIT: ("#374151", "#f3f4f6"), care.NOT_NEEDED: ("#065f46", "#e7f6ef"),
        care.ASK_OTHERS: ("#374151", "#f3f4f6")}
LAST_BOOKINGS = {"AC service or repair": "ac", "Water purifier (RO) service": "ro", "Geyser service": "geyser",
                 "Bathroom or kitchen cleaning": "deep_clean", "Full home cleaning": "deep_clean",
                 "Sofa or mattress cleaning": "sofa", "Pest control": "pest", "Chimney cleaning": "chimney",
                 "Salon or spa at home": "salon", "Plumber, electrician or carpenter": None, "Something else": None}
EXAMPLES = ["My AC isn't cooling", "When should I service my AC?", "Technician says the AC gas is low",
            "Does UC clean water tanks?", "I can smell gas in the kitchen", "geyser garam nahi kar raha"]

st.set_page_config(page_title="Next at home · Urban Company prototype", page_icon="🏠", layout="centered")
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


def example_home():
    st.session_state.update({
        "city": "Pune", "owned": "Rented", "household": "With flatmates", "acs": 2, "ro": True, "geyser": True,
        "chimney": False, "sofa": True, "pets": False, "pests": False, "hard": "Don't know", "fried": False,
        "last_booking": "Bathroom or kitchen cleaning", "last_booking_when": "1 month ago",
        "w_ac": "About a year ago", "w_ro": "5 months ago", "w_geyser": "Never, or I don't remember",
        "w_sofa": "8 months ago", "w_pest": "Never, or I don't remember", "w_salon": "Never, or I don't remember",
        "rhythm": "Every 4 months", "salon_rhythm": "No fixed gap", "shown": True})
    note("filled the example home")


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
st.title("Next at home")
st.caption("A job just got done. What does your home need next, and what doesn't it? Tell it about your home: it "
           "shows the next 90 days, explains every date, and answers questions about anything at home.")
models_ready()
try_tab, about_tab = st.tabs(["Try the prototype", "Behind the prototype"])

# ================================================================== try the prototype
with try_tab:
    st.subheader("① Your home")
    st.caption("Two minutes. Approximate answers are fine. Nothing here is saved.")
    st.button("Fill an example home (for a quick look)", on_click=example_home)

    c1, c2, c3 = st.columns(3)
    city = c1.selectbox("City", list(CITIES), key="city")
    owned = c2.radio("Your home is", ["Rented", "Owned"], horizontal=True, key="owned") == "Owned"
    household = c3.selectbox("Who lives there", HOUSEHOLDS, index=1, key="household")

    c1, c2 = st.columns(2)
    last_booking = c1.selectbox("Your last Urban Company booking", list(LAST_BOOKINGS), key="last_booking")
    last_when = c2.selectbox("When was it done?", WHEN, index=1, key="last_booking_when")
    booked_key = LAST_BOOKINGS[last_booking]

    st.markdown("**What's in your home**")
    c1, c2, c3 = st.columns(3)
    acs = c1.number_input("Number of ACs", 0, 8, 1, key="acs")
    has_ro = c1.checkbox("Water purifier (RO)", True, key="ro")
    has_geyser = c2.checkbox("Geyser", True, key="geyser")
    has_chimney = c2.checkbox("Kitchen chimney", False, key="chimney")
    has_sofa = c3.checkbox("Fabric sofa", True, key="sofa")
    has_pets = c3.checkbox("Pets", False, key="pets")
    c1, c2, c3 = st.columns(3)
    pests = c1.checkbox("Seen pests this month", False, key="pests")
    fried = c2.checkbox("Lots of frying at home", False, key="fried", disabled=not has_chimney)
    hard = c3.selectbox("Hard water (white marks on taps)?", ["Don't know", "Yes", "No"], key="hard")

    st.markdown("**When was each last done?** (by anyone, on any app or locally)")
    asks = [("ac", "AC service", acs > 0), ("ro", "RO check-up", has_ro), ("geyser", "Geyser check-up", has_geyser),
            ("chimney", "Chimney technician clean", has_chimney), ("sofa", "Sofa deep clean", has_sofa),
            ("deep_clean", "Bathroom & kitchen deep clean", True), ("pest", "Pest treatment", True),
            ("salon", "Salon or grooming at home", True)]
    last = {}
    cols = st.columns(2)
    shown_asks = [a for a in asks if a[2]]
    for n, (key, label, _) in enumerate(shown_asks):
        if key == booked_key:
            cols[n % 2].selectbox(label, [last_when], key=f"lock_{key}", disabled=True,
                                  help="From your last booking above")
            last[key] = last_when
        else:
            last[key] = cols[n % 2].selectbox(label, WHEN, index=len(WHEN) - 1, key=f"w_{key}")
    c1, c2 = st.columns(2)
    rhythm = c1.selectbox("How often do you like a deep clean?", list(RHYTHMS), index=2, key="rhythm")
    salon_rhythm = c2.selectbox("How often do you like a salon visit?", list(SALON_RHYTHMS), index=3,
                                key="salon_rhythm")

    home = Home(city=city, owned=owned, household=household, acs=int(acs), has_ro=has_ro, has_geyser=has_geyser,
                has_chimney=has_chimney, has_fabric_sofa=has_sofa, has_pets=has_pets, pests_seen=pests,
                hard_water=hard, cooks_fried=fried and has_chimney, deep_clean_rhythm=rhythm,
                salon_rhythm=salon_rhythm, last=last)

    if st.button("Show my next 90 days", type="primary"):
        st.session_state["shown"] = True
        note("showed the care list", city=city, last_booking=last_booking)

    if st.session_state.get("shown"):
        items = care.care_list(home, TODAY)
        c = care.counts(items)
        st.subheader("② Your next 90 days")
        m = st.columns(4)
        m[0].metric("Due now", c[care.DUE_NOW])
        m[1].metric("In 90 days", c[care.DUE_SOON])
        m[2].metric("Not sure", c[care.NOT_SURE])
        m[3].metric("Not needed", c[care.NOT_NEEDED])
        st.caption("Every date comes with its reason. If you can't remember when something was done, it says "
                   "**Not sure** and lists signs to check, rather than telling you to book.")

        def card(i: care.Item):
            with st.container(border=True):
                when = ""
                if i.due and i.status in (care.DUE_SOON, care.LATER):
                    when = f" · by {nice(i.due)}"
                st.markdown(f"**{i.title}**{pill(i.status)}<span class='src'>{when}</span>", unsafe_allow_html=True)
                st.markdown(i.why)
                if i.signs:
                    st.markdown("Signs to check: " + "; ".join(tools.lc_first(s) for s in i.signs) + ".")
                bits = [f"Who: {i.who}"]
                if i.who == "A professional":
                    key, section = coverage.find(i.title)
                    if section:
                        bits.append(f"On Urban Company: {section}")
                st.caption(" · ".join(bits))
                if i.checklist_key in care.CHECKLIST:
                    with st.expander("What a good job includes"):
                        for line in care.CHECKLIST[i.checklist_key]:
                            st.markdown(f"- {line}")
                if i.source[1]:
                    st.markdown(f"<span class='src'>Source: <a href='{i.source[1]}' target='_blank'>{i.source[0]}</a>"
                                "</span>", unsafe_allow_html=True)
                elif i.source[0]:
                    st.markdown(f"<span class='src'>Source: {i.source[0]}</span>", unsafe_allow_html=True)

        top = [i for i in items if i.status in (care.DUE_NOW, care.DUE_SOON, care.NOT_SURE)]
        if not top:
            st.success("Nothing needs doing in the next 90 days. That's a fine answer: you don't need to book anything.")
        for i in top:
            card(i)
        rest = {"Later": [i for i in items if i.status == care.LATER],
                "Habits you can do yourself": [i for i in items if i.status == care.HABIT],
                "Not needed, or not your job": [i for i in items if i.status in (care.NOT_NEEDED, care.ASK_OTHERS)]}
        for label, group in rest.items():
            if group:
                with st.expander(f"{label} ({len(group)})"):
                    for i in group:
                        card(i)

        # ---------------------------------------------------------- ask
        st.subheader("③ Ask about anything at home")
        st.caption("Something broken, a date, what a technician should do, or whether Urban Company offers it. "
                   "English or Hinglish.")
        for row in (EXAMPLES[:3], EXAMPLES[3:]):
            ex = st.columns(3)
            for n, q in enumerate(row):
                ex[n].button(q, key=f"ex_{q}", width="stretch", on_click=queue_question, args=(q,))
        with st.form("ask_form", clear_on_submit=False, border=False):
            text = st.text_input("Your question", key="ask_text", placeholder="e.g. bathroom tap drips even when it's closed")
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

        # ---------------------------------------------------------- reminders
        st.subheader("④ Save your reminders")
        rem = ics.reminders(items, TODAY)
        if rem:
            st.dataframe(pd.DataFrame([{"Reminder on": nice(d), "For": i.title, "Status": i.status} for d, i in rem]),
                         hide_index=True, width="stretch")
            if st.download_button("Download calendar file (.ics)", ics.build(items, TODAY),
                                  file_name="next-at-home.ics", mime="text/calendar"):
                note("downloaded reminders", count=len(rem))
            st.caption("Opens in Google Calendar, Apple Calendar or Outlook. Each reminder comes a week before the "
                       "date, with the reason and the good-job checklist. Nothing is sent: only you have this file.")
        else:
            st.caption("No dated reminders for the next 12 months.")

        with st.expander("Test notes (for user testing)"):
            done = st.radio("Could you finish the task?", ["Yes", "Partly", "No"], horizontal=True, key="t_done")
            surprise = st.text_input("Anything surprising or confusing?", key="t_note")
            if st.button("Save note"):
                note("tester note", finished=done, comment=surprise)
                st.toast("Saved in this session.")
            notes = pd.DataFrame(st.session_state.get("notes", []))
            if not notes.empty:
                st.dataframe(notes, hide_index=True, width="stretch")
                st.download_button("Download test notes (.csv)", notes.to_csv(index=False), "test-notes.csv", "text/csv")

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
        "**What it does instead:** it turns what the customer tells it into a 90-day list with a reason for every "
        "date, says plainly what isn't needed, answers questions about anything at home, and lets the customer "
        "save reminders to their own calendar.")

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
