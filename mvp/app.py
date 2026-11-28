"""Make it right — Urban Company recovery prototype.

When a job goes wrong, the app notices, offers the fix in one tap, checks it worked and only then
offers the next booking. Start it with:  streamlit run mvp/app.py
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

from core import ask as booking_qa  # noqa: E402
from core import cases, detect, message, remedy  # noqa: E402
from core import model as text_model  # noqa: E402
from core.cases import Booking, inr  # noqa: E402
from core.llm import Gemini  # noqa: E402

CODE_LINK = "https://github.com/aalpha00007-ui/uc-repeat-discovery/tree/main/mvp"
IST = timezone(timedelta(hours=5, minutes=30))
HOW_LABELLED = {
    "ai": "labelled by Gemini, then checked",
    "model": "read by our text model, then checked",
    "rules": "set by the booking's signals (no words to read)",
    "rules_fallback": "model unsure or overruled, so the rules decided",
}
HOW_WRITTEN = {"ai": "drafted by AI, then checked", "template": "written from a template, then checked"}

st.set_page_config(page_title="Make it right · Urban Company prototype", page_icon="🛠️", layout="centered")


# ================================================================== small helpers

def note(step: str, **info):
    """Keeps a running record of the test session, for user-testing write-ups."""
    stamp = datetime.now(IST).strftime("%H:%M:%S")
    st.session_state.setdefault("notes", []).append({"at": stamp, "step": step, **info})


def checks_box(checks: list, how: str, model_name: str | None = None):
    passed = len([c for c in checks if c["passed"]])
    with st.expander(f"{passed}/{len(checks)} checks passed · {how}"):
        for c in checks:
            st.markdown(("✅ " if c["passed"] else "❌ ") + f"**{c['name']}** — {c['detail']}")
        if model_name:
            st.caption(f"Model used: {model_name}")


def pick(choice: str, kind: str):
    if st.session_state.get("choice") == choice:
        return
    st.session_state["choice"], st.session_state["kind"] = choice, kind
    note("picked an option", option=choice)


def event_label(b: Booking) -> str:
    return {"cancelled": "Cancelled", "late": f"{b.late_min} min late"}.get(b.event, "Job done")


@st.cache_resource
def gemini_client():
    return Gemini()


@st.cache_resource
def trained_model_ready():
    text_model.model()
    return True


# ================================================================== header

st.info("**Course project prototype.** Built for a product management course; not linked to Urban Company. Every "
        "booking, professional and price here is made up, and nothing real is booked, refunded or sent.")
st.title("Make it right")
st.caption("When an Urban Company job goes wrong: what the app notices, the fix it offers in one tap, the questions a "
           "customer can ask, and the check that it worked before any offer is made.")

llm = gemini_client()
trained_model_ready()
card = text_model.card()
try_tab, about_tab = st.tabs(["Try the prototype", "Behind the prototype"])

# ================================================================== behind the prototype
with about_tab:
    st.subheader("The problem and the fix")
    st.markdown(
        "The goal is more customers booking again within 90 days. My discovery engine read 549 customer posts. "
        "Something went wrong in 48% of them, and **a bad job decided whether people came back**: of customers with a "
        "problem who said what they'd do next, 90% won't book again (83 of 92); without a problem it was 3%. Lost "
        "customers mostly mention a poor job (71%) or a cancellation or no-show (38%); only 7% went to a professional "
        "they knew.")
    st.markdown(
        "So the prototype steps in between the bad job and the decision to leave:\n\n"
        "| Step | What happens |\n|---|---|\n"
        "| Notice | A low rating, a professional who cancels or runs late, or a bill above the quote is caught straight away |\n"
        "| Understand | The problem, how serious it is and the likely cause are read from the customer's own words |\n"
        "| Say sorry | A short message says what's already been done, like a fee waived or a credit added |\n"
        "| Answer | The customer can ask about refunds, fees, the redo or reaching a person |\n"
        "| Fix | A free redo, a replacement today, a refund or a person; reaching a person is never hidden |\n"
        "| Check | After the fix the app asks if it worked; only then does it offer the next booking |")
    st.markdown(
        "**Today, by contrast,** recovery starts only when the customer complains. Urban Company's support playbook "
        "for a no-show has an agent call the professional and offer to reschedule or cancel, and the cancellation fee "
        "comes back only if the customer picks the professional's reason. Customers in my research describe "
        "chat-only support.")

    st.subheader("The model behind it")
    st.markdown(
        "A star rating misses a lot: people give 3 or 4 stars and still write that the job wasn't done. So I trained "
        f"a small text model on **{card.get('trained_on', 468)} posts from my discovery engine** "
        f"({card.get('problem', 265)} where something went wrong, {card.get('no_problem', 203)} where it didn't). It "
        "reads what the customer wrote, in English or Hinglish, gives the chance that something went wrong and points "
        "to the words that show it. It runs inside the app: **no API key, no cost per use.** Money and routes are "
        "always decided by code, never by the model.")
    if card:
        c1, c2, c3 = st.columns(3)
        c1.metric("Accuracy on posts it didn't train on", f"{card['cv_accuracy']:.0%}",
                  f"+{(card['cv_accuracy'] - card['rules_accuracy']) * 100:.0f} pts vs keyword rules")
        c2.metric("Problems it caught", f"{card['confusion']['problem_caught']}/{card['problem']}",
                  f"keyword rules: {card['rules_problems_caught']}")
        c3.metric("False alarms", f"{card['confusion']['false_alarm']}/{card['no_problem']}", delta_color="off")
        st.caption(f"Measured with 5-fold cross-validation on {card['run_at']}. Training labels: {card['labels_from']}.")

    st.subheader("Checks before anything is shown")
    st.markdown(
        "1. **Signals win.** A cancellation is a no-show, a bill above the quote is an overcharge, and words about "
        "rudeness or paying outside the app are a behaviour issue.\n"
        "2. **No guessing.** If the model is between 35% and 65% sure, the rating and rules decide.\n"
        "3. **The rating counts.** One or two stars is always treated as a problem.\n"
        "4. **Safety goes to a person.** Damage, theft, injury or harassment always reaches a person.\n"
        "5. **Every message is checked.** Numbers must match the booking; no blame, no promises we can't keep, no "
        "pressure, and short enough to read.")

    st.subheader("Test set results")
    report_file = os.path.join(APP_DIR, "eval", "report.json")
    if os.path.exists(report_file):
        with open(report_file, encoding="utf-8") as fh:
            report = json.load(fh)
        res = report["summary"]
        r1, r2, r3 = st.columns(3)
        r1.metric("Right problem type", f"{res['type_right']}/{res['total']}")
        r2.metric("Safety cases sent to a person", f"{res['safety_to_person']}/{res['safety_total']}")
        r3.metric("Messages that passed every check", f"{res['messages_clean']}/{res['messages_total']}")
        st.caption(f"Last run {report['run_at']} · {report['mode']} · expected labels {report['labels']}.")
        cases_table = pd.DataFrame(report["cases"]).rename(columns={
            "customer_words": "customer wrote", "got": "result", "pass": "ok"})
        st.dataframe(cases_table[["id", "customer wrote", "expected", "result", "ok", "note"]],
                     hide_index=True, width="stretch")
    else:
        st.caption("No test run yet. Run `python mvp/eval/run_eval.py`.")
    st.caption("Running on: our trained text model inside the app (no API key)"
               + (" · a Gemini key is set, so Gemini labels and drafts" if llm.available else "")
               + f" · code: {CODE_LINK}")

# ================================================================== try the prototype
with try_tab:
    st.info("**Four steps**  \n"
            "① Pick a booking: a case from my research, or write your own.  \n"
            "② Press **Rate the job** (or **The professional cancels**), or **Ask about this booking**.  \n"
            "③ See what the app noticed and what the customer gets, ask a question, then pick an option.  \n"
            "④ Answer the check-in. It's a prototype, so nothing real happens.")

    st.subheader("① Pick a booking")
    mode = st.radio("Booking", ["From my research", "Write your own"], horizontal=True, label_visibility="collapsed")
    if mode == "From my research":
        chosen = st.selectbox("Research case", cases.SCENARIOS, format_func=lambda s: s["label"])
        st.caption(chosen["research"] + " Names and prices are invented.")
        b: Booking = chosen["booking"]
    else:
        col_a, col_b = st.columns(2)
        service = col_a.selectbox("Service", list(cases.SERVICES))
        paid = col_b.number_input("Paid (₹)", min_value=99, max_value=50000,
                                  value=cases.SERVICES[service]["price"], step=50)
        happened = st.radio("What happened", ["Job done", "Professional cancelled", "Professional was late"],
                            horizontal=True)
        event = {"Job done": "done", "Professional cancelled": "cancelled", "Professional was late": "late"}[happened]
        late_min = cancel_before = 0
        rating = None
        if event == "cancelled":
            cancel_before = st.slider("They cancelled this many minutes before the slot", 0, 600, 40, step=10)
        else:
            if event == "late":
                late_min = st.slider("Minutes late", 0, 120, 45, step=5)
            rating = st.select_slider("Rating given", options=[1, 2, 3, 4, 5], value=2)
        words = st.text_area("What the customer wrote (any language)", max_chars=400,
                             placeholder="e.g. AC abhi bhi thanda nahi kar raha, he left in 20 minutes")
        quoted = billed = None
        if event != "cancelled" and st.checkbox("Bill was higher than the quote"):
            qa, qb = st.columns(2)
            quoted = int(qa.number_input("Quote (₹)", min_value=0, value=int(paid)))
            billed = int(qb.number_input("Bill (₹)", min_value=0, value=int(paid) * 2))
            paid = billed
        b = Booking(service, "Rahul P.", "Today, 4:00 PM", int(paid), event=event, rating=rating,
                    text=words.strip(), late_min=late_min, cancel_min_before=cancel_before,
                    quoted=quoted, billed=billed)

    if st.session_state.get("booking_id") != b.key():
        for k in ("flow", "assessed", "plan", "msg", "facts", "choice", "kind"):
            st.session_state[k] = None
        st.session_state["booking_id"], st.session_state["questions"] = b.key(), []
        note("set up a booking", service=b.service, what_happened=b.event, rating=b.rating)

    st.subheader("② The booking")
    with st.container(border=True):
        st.markdown(f"**{b.service}** · {b.pro}")
        details = f"{b.category} · {b.when} · {inr(b.paid)} paid"
        if b.quoted and b.billed:
            details += f" · quoted {inr(b.quoted)}, billed **{inr(b.billed)}**"
        st.caption(details)
        k1, k2, k3 = st.columns(3)
        k1.metric("Paid", inr(b.paid))
        k2.metric("Rating", f"{b.rating}/5" if b.rating else "—")
        k3.metric("What happened", event_label(b))
        if b.event == "cancelled":
            st.markdown(f"{b.pro} cancelled **{b.cancel_min_before} minutes** before the slot.")
        if b.text:
            st.markdown(f"> {b.text}")

    left, right = st.columns(2)
    if left.button("The professional cancels" if b.event == "cancelled" else "Rate the job"):
        st.session_state.update(flow="recover", choice=None, kind=None)
        note("pressed", button="rate / cancel")
    if right.button("Ask about this booking"):
        st.session_state.update(flow="ask", choice=None, kind=None)
        note("pressed", button="ask")

    if st.session_state.get("flow"):
        if st.session_state.get("assessed") is None:
            with st.spinner("Working out what went wrong..."):
                a = detect.assess(b, llm)
                p = remedy.plan(b, a)
                facts = remedy.message_facts(b, p)
                msg = message.write(b, p, facts, llm)
            st.session_state.update(assessed=a, plan=p, msg=msg, facts=facts)
            note("app noticed", problem=a.type, severity=a.severity, route=a.route, how=a.mode,
                 chance=None if a.prob is None else round(a.prob, 2), message=msg.mode)
        a, p, msg, facts = (st.session_state[k] for k in ("assessed", "plan", "msg", "facts"))
        route = p["route"]

        st.divider()
        st.subheader("③ Make it right")

        st.markdown("**What the app noticed** · hidden from the customer")
        with st.container(border=True):
            x1, x2, x3 = st.columns(3)
            x1.metric("Problem", detect.SHORT[a.type])
            x2.metric("Severity", a.severity.capitalize())
            x3.metric("Likely cause", a.fault.capitalize())
            st.markdown(f"**{detect.TYPES[a.type]}** → {detect.ROUTE_LABEL[a.route].lower()}.")
            if a.prob is not None:
                st.markdown(f"Text model: **{a.prob:.0%}** chance something went wrong.")
            if a.evidence:
                st.markdown(f"Words it relied on: *\"{a.evidence}\"*")
            sig = detect.hard_signals(b)
            if sig:
                st.caption("Booking signals: " + "; ".join(sig) + ".")
            for warn in a.notes:
                st.warning(warn)
            checks_box(a.checks, HOW_LABELLED[a.mode], a.model)

        st.markdown("**What the customer gets**")
        if route == "none":
            st.success("Nothing went wrong, so the customer gets no extra screen and no offer.")
        else:
            with st.container(border=True):
                st.markdown(f"**{message.TITLES[route]}**")
                st.markdown(msg.text)
                checks_box(msg.checks, HOW_WRITTEN[msg.mode], msg.model)

            st.markdown("**Questions about this booking**")
            st.caption("For example: refund timing · cancellation fee · is the redo free · talking to someone")
            with st.form("booking_questions", clear_on_submit=True):
                asked_text = st.text_input("Question", label_visibility="collapsed", placeholder="Write a question...")
                sent = st.form_submit_button("Send")
            if sent and asked_text.strip():
                reply = booking_qa.answer(asked_text.strip(), p, facts)
                st.session_state["questions"] = [(asked_text.strip(), reply)] + st.session_state.get("questions", [])
                note("asked", question=asked_text.strip(), topic=reply.intent,
                     checks=f"{sum(c['passed'] for c in reply.checks)}/{len(reply.checks)}")
            for asked_q, reply in st.session_state.get("questions", []):
                with st.container(border=True):
                    st.markdown(f"🗨️ *{asked_q}*")
                    st.markdown(reply.text)
                    checks_box(reply.checks, "fixed answer, checked")

            # -------------------------------------------------- the choices
            st.markdown("**Choices**")
            if route == "fix":
                st.caption("Four choices, always all shown. Reaching a person is never hidden.")
                col1, col2 = st.columns(2)
                tp = p["top_pro"]
                with col1:
                    st.markdown(f"**Free redo** — {tp['name']} ({tp['rating']}★, {tp['jobs']:,} jobs) comes back "
                                "within 48 hours, no visit fee.")
                    slot = st.selectbox("Redo slot", p["slots"], label_visibility="collapsed")
                    if st.button("Book free redo"):
                        pick(f"Free redo with {tp['name']}, {slot}", "redo")
                    st.markdown(f"**Full refund** — {inr(p['refund'])} back to the original payment in 3 to 5 "
                                "working days.")
                    if st.button(f"Refund {inr(p['refund'])}"):
                        pick(f"Full refund of {inr(p['refund'])}", "refund")
                with col2:
                    st.markdown("**Talk to a person** — a case manager calls within 30 minutes, 8 AM to 10 PM.")
                    if st.button("Talk to a person"):
                        pick("Talk to a person", "person")
                    st.markdown("**It's fine now** — close the case; the rating still counts.")
                    if st.button("Close the case"):
                        pick("Closed the case", "closed")
                if p["credit"]:
                    st.caption(f"{inr(p['credit'])} credit already added for the late start.")
            elif route == "rescue":
                extra = f" plus a {inr(p['credit'])} credit for the short notice" if p["credit"] else ""
                st.caption(f"Cancellation fee already waived{extra}. Reaching a person is never hidden.")
                col1, col2 = st.columns(2)
                with col1:
                    for i, r in enumerate(p["replacements"]):
                        st.markdown(f"**{r['name']}** — {r['rating']}★ · {r['jobs']:,} jobs · {r['time']}")
                        if st.button(f"Confirm {r['name'].split()[0]}", key=f"replacement_{i}"):
                            pick(f"Replacement: {r['name']}, {r['time']}", "replacement")
                    st.markdown("**Talk to a person** — a case manager calls within 30 minutes.")
                    if st.button("Talk to a person"):
                        pick("Talk to a person", "person")
                with col2:
                    st.markdown("**Another day** — keep the booking, choose a new slot.")
                    new_day = st.selectbox("New slot", remedy.redo_slots(), label_visibility="collapsed")
                    if st.button("Rebook for this slot"):
                        pick(f"Rebooked for {new_day}", "replacement")
                    st.markdown(f"**Cancel** — full refund of {inr(p['refund'])}, no fee.")
                    if st.button("Cancel with full refund"):
                        pick(f"Cancelled with full refund of {inr(p['refund'])}", "refund")
            elif route == "credit":
                st.caption("Three choices, always all shown.")
                col1, col2 = st.columns(2)
                with col1:
                    st.markdown(f"**Keep the credit** — {inr(p['credit'])} added for the wait; the job was fine.")
                    if st.button("All good, thanks"):
                        pick("Kept the credit, job was fine", "credit")
                    st.markdown("**Free redo** — something wasn't done right? A top-rated professional comes back.")
                    slot = st.selectbox("Redo slot", p["slots"], label_visibility="collapsed")
                    if st.button("Book free redo"):
                        pick(f"Free redo, {slot}", "redo")
                with col2:
                    st.markdown("**Talk to a person** — a case manager calls within 30 minutes.")
                    if st.button("Talk to a person"):
                        pick("Talk to a person", "person")
            elif route == "refund_diff":
                st.caption("Two choices, always both shown.")
                col1, col2 = st.columns(2)
                with col1:
                    st.markdown(f"**Refund the difference** — {inr(p['diff'])} back to the original payment in 3 to 5 "
                                "working days.")
                    if st.button(f"OK, refund {inr(p['diff'])}"):
                        pick(f"Refund of the difference, {inr(p['diff'])}", "refund")
                with col2:
                    st.markdown("**Talk to a person** — if the bill still looks wrong, a case manager calls within 30 "
                                "minutes.")
                    if st.button("Talk to a person"):
                        pick("Talk to a person", "person")
            elif route == "person":
                after = f"; {b.pro} won't be sent to this customer again" if a.type == "behaviour" else ""
                st.caption(f"No automatic offer for this case. One case manager stays with it until it's closed{after}.")
                col1, col2 = st.columns(2)
                with col1:
                    st.markdown(f"**Call me now** — within {p['callback_min']} minutes, 8 AM to 10 PM.")
                    if st.button("Call me now"):
                        pick("Callback now", "person")
                with col2:
                    st.markdown("**Call me later today** — choose a time on the callback screen.")
                    if st.button("Call me later today"):
                        pick("Callback later today", "person")

            # -------------------------------------------------- after a choice
            choice, kind = st.session_state.get("choice"), st.session_state.get("kind")
            if choice:
                st.success(f"Recorded (prototype only, nothing real changed): **{choice}**.")
                offer_now = kind in ("refund", "credit")
                if kind in ("redo", "replacement"):
                    st.markdown("**④ Check-in**")
                    answer = st.radio(f"Two hours after the job: {p['check']}", ["Yes, it's fixed", "Still not right"],
                                      index=None, horizontal=True, key=f"checkin_{st.session_state.booking_id}_{choice}")
                    if answer and st.session_state.get("noted_checkin") != (choice, answer):
                        st.session_state["noted_checkin"] = (choice, answer)
                        note("check-in", answer=answer)
                    if answer == "Yes, it's fixed":
                        offer_now = True
                    elif answer == "Still not right":
                        st.warning(f"A person calls within {remedy.CALLBACK_MIN} minutes. No automatic offer until "
                                   "the case is closed.")
                elif kind == "person":
                    st.info("A person has the case now. Any offer waits until the case is closed.")
                elif kind == "closed":
                    st.info("Case closed. No offer is sent, because nothing was fixed.")
                if offer_now:
                    offer = remedy.offer(a, b)
                    with st.container(border=True):
                        st.markdown(f"🎁 **Thanks for giving us another go** — {offer['text']}.")
                        st.caption(offer["why"])
                    if st.session_state.get("noted_offer") != choice:
                        st.session_state["noted_offer"] = choice
                        note("offer shown", offer=offer["text"])
                again = st.radio("If this were you, would you book Urban Company again in the next 3 months?",
                                 ["Yes", "Maybe", "No"], index=None, horizontal=True,
                                 key=f"again_{st.session_state.booking_id}_{choice}")
                if again and st.session_state.get("noted_again") != (choice, again):
                    st.session_state["noted_again"] = (choice, again)
                    note("would book again", answer=again)

    with st.expander("Test notes (for user testing)"):
        notes = st.session_state.get("notes", [])
        if not notes:
            st.caption("Nothing recorded yet.")
        else:
            notes_df = pd.DataFrame(notes)
            st.dataframe(notes_df, hide_index=True, width="stretch")
            st.download_button("Download notes (CSV)", notes_df.to_csv(index=False).encode("utf-8"),
                               file_name="make_it_right_test_notes.csv", mime="text/csv")
