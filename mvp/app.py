"""Make it right: win back Urban Company customers after a bad job (concept prototype).

Run locally:  streamlit run mvp/app.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from core import ask as askmod  # noqa: E402
from core import cases, detect, message, remedy  # noqa: E402
from core import model as mdl  # noqa: E402
from core.cases import Booking, inr  # noqa: E402
from core.llm import Gemini  # noqa: E402

REPO_URL = "https://github.com/aalpha00007-ui/uc-repeat-discovery/tree/main/mvp"
MODE_LABEL = {
    "ai": "Labelled by Gemini, checked by code",
    "model": "Read by our trained model, checked by code",
    "rules": "Set by signals and rules (no words to read)",
    "rules_fallback": "Model unsure or overruled, so rules decided",
}
MSG_LABEL = {"ai": "Written by AI, checked by code", "template": "Template answer, checked by code"}

st.set_page_config(page_title="Make it right · UC prototype", page_icon="🧭", layout="centered")


# ------------------------------------------------------------------ helpers

def log(event: str, **details):
    st.session_state.setdefault("log", []).append(
        {"time": pd.Timestamp.now(tz="Asia/Kolkata").strftime("%d %b %H:%M:%S"), "event": event, **details})


@st.cache_resource
def get_llm():
    return Gemini()


@st.cache_resource
def warm_model():
    mdl.model()
    return True


def show_checks(checks: list, label: str, model: str | None = None):
    ok = sum(1 for c in checks if c["passed"])
    with st.expander(f"Quality checks: {ok} of {len(checks)} passed · {label}"):
        for c in checks:
            mark = "✓" if c["passed"] else "✗"
            st.markdown(f"{mark} **{c['name']}**: {c['detail']}")
        if model:
            st.caption(f"Model: {model}")


def choose(choice: str, kind: str):
    if st.session_state.get("choice") != choice:
        st.session_state.update(choice=choice, kind=kind)
        log("decided", choice=choice)


def what_happened(b: Booking) -> str:
    if b.event == "cancelled":
        return "Cancelled"
    if b.event == "late":
        return f"{b.late_min} min late"
    return "Job done"


# ------------------------------------------------------------------ page

st.info("**Concept prototype** for a product course project. Not affiliated with Urban Company. Bookings, "
        "professionals and prices are made up. **Nothing real is booked, refunded or messaged.**")
st.title("Make it right")
st.caption("What an Urban Company customer sees when a job goes wrong: what UC noticed, the fix in one tap, every "
           "option explained, and a check that it worked before anything else is offered.")

llm = get_llm()
warm_model()
card = mdl.card()
tab_try, tab_how = st.tabs(["Try it", "How it works and quality"])

with tab_how:
    st.subheader("What this prototype does")
    st.markdown(
        "Urban Company wants more customers to book again within 90 days. In our research (549 customer posts), "
        "something went wrong in 48% of them, and **a bad job decided whether people came back**: 90% of customers "
        "with a problem who said what they'd do next won't book again (83 of 92), against 3% of those without one. "
        "Most leave after a poor job (71% of lost customers) or a cancellation or no-show (38%), not to go to a "
        "professional they knew (7%).\n\n"
        "This screen sits between the bad job and the customer's decision to leave:\n"
        "0. **What happened?** UC notices a low rating, a professional who cancels or runs late, or a bill above the "
        "quote, the moment it happens.\n"
        "1. **What UC noticed:** the problem, how serious it is and the likely cause, read from the customer's own "
        "words.\n"
        "2. **What the customer sees:** a short apology that says what's already done, such as a fee waived or a "
        "credit added.\n"
        "3. **Ask anything:** plain answers about this booking: refunds, fees, the free redo, who to talk to.\n"
        "4. **Your options:** a free redo, a replacement today, a refund or a person. Talking to a person is never "
        "hidden.\n"
        "5. **Did it work?** UC checks after the fix, and only then sends an offer for the next booking.\n\n"
        "**Compared with Urban Company today:** recovery starts only when the customer complains. Its support "
        "playbook for a no-show has an agent call the professional and offer rescheduling or cancellation, and the "
        "cancellation fee is refunded only if the customer cancels under the professional's reason. Customers in "
        "our research describe chat-only support.")

    st.subheader("Where AI earns its place")
    st.markdown(
        "Star ratings alone miss a lot: people give 3 or 4 stars and still write that the job wasn't done. "
        f"**The AI is a small text model trained on {card.get('trained_on', 468)} customer posts from our discovery "
        f"engine** ({card.get('problem', 265)} where something went wrong, {card.get('no_problem', 203)} where it "
        "didn't). It reads the customer's own words, in English or Hinglish, says how likely it is that something "
        "went wrong, and points to the part of the message that shows it. **It runs inside the app, so there's no "
        "API key and no cost per use.** Code decides every rupee and every route; the model never sets money.")
    if card:
        k1, k2, k3 = st.columns(3)
        k1.metric("Right on unseen posts", f"{card['cv_accuracy']:.0%}",
                  f"+{(card['cv_accuracy'] - card['rules_accuracy']) * 100:.0f} pts vs keyword rules")
        k2.metric("Problems caught", f"{card['confusion']['problem_caught']} of {card['problem']}",
                  f"rules caught {card['rules_problems_caught']}")
        k3.metric("False alarms", f"{card['confusion']['false_alarm']} of {card['no_problem']}", delta_color="off")
        st.caption(f"5-fold cross-validation: the model is tested on posts it didn't train on. Labels came from "
                   f"{card['labels_from']}. Measured {card['run_at']}.")

    st.subheader("Quality checks on every answer")
    st.markdown(
        "- **Signals first:** a cancellation is always a no-show; a bill above the quote is an overcharge; words about "
        "rudeness or asking to pay outside the app are a behaviour issue.\n"
        "- **The model must be sure:** between 35% and 65% it's too close to call, so the rating and rules decide.\n"
        "- **It must agree with the rating:** a 1 or 2 star rating always counts as a problem.\n"
        "- **Safety goes to a person:** words about damage, theft, injury or harassment always reach a person, "
        "whatever the model says.\n"
        "- **Every message is checked:** numbers must match the booking, no blame on the customer, no promises we "
        "can't keep (\"guarantee\", \"never again\"), no pressure, short enough to read.")

    st.subheader("Golden set results")
    report_path = HERE / "eval" / "report.json"
    if report_path.exists():
        report = json.loads(report_path.read_text())
        s = report["summary"]
        g1, g2, g3 = st.columns(3)
        g1.metric("Right problem type", f"{s['type_right']} of {s['total']}")
        g2.metric("Safety cases to a person", f"{s['safety_to_person']} of {s['safety_total']}")
        g3.metric("Messages passing checks", f"{s['messages_clean']} of {s['messages_total']}")
        st.caption(f"Run on {report['run_at']} · labels by: {report['mode']} · expected labels: {report['labels']}")
        st.dataframe(pd.DataFrame(report["cases"])[["id", "customer_words", "expected", "got", "pass", "note"]],
                     width="stretch", hide_index=True)
    else:
        st.caption("No evaluation report yet. Run: python mvp/eval/run_eval.py")
    st.subheader("Status")
    st.caption(f"AI: trained text model, running inside the app (no API key)"
               f"{' · Gemini key found, so Gemini labels and writes' if llm.available else ''} · Code: {REPO_URL}")

with tab_try:
    st.info("**How to try it**  \n"
            "1. **Choose a booking:** keep a case from our research, or pick **Write your own**.  \n"
            "2. **Scroll down and tap Rate the job** (or **The professional cancels**), or **Ask about this booking**.  \n"
            "3. **Read what UC noticed** and what the customer sees, ask anything, then pick an option.  \n"
            "4. **Answer the check-in.** Nothing real changes.")

    # ---------------------------------------------------------- 1. booking
    st.subheader("1. Set up a booking to test")
    source = st.radio("Start from", ["A case from our research", "Write your own"], horizontal=True)
    if source == "A case from our research":
        pick = st.selectbox("Case", cases.SCENARIOS, format_func=lambda s: s["label"])
        st.caption(f"{pick['research']} (Names and prices are made up.)")
        b: Booking = pick["booking"]
    else:
        c1, c2 = st.columns(2)
        service = c1.selectbox("Service", list(cases.SERVICES))
        paid = c2.number_input("Amount paid (₹)", min_value=99, max_value=50000,
                               value=cases.SERVICES[service]["price"], step=50)
        what = st.radio("What happened", ["The job was done", "The professional cancelled",
                                          "The professional was late"], horizontal=True)
        event = {"The job was done": "done", "The professional cancelled": "cancelled",
                 "The professional was late": "late"}[what]
        late_min = cancel_before = 0
        rating = None
        if event == "cancelled":
            cancel_before = st.slider("Minutes before the slot that they cancelled", 0, 600, 40, step=10)
        else:
            if event == "late":
                late_min = st.slider("Minutes late", 0, 120, 45, step=5)
            rating = st.select_slider("Customer's rating", options=[1, 2, 3, 4, 5], value=2)
        text = st.text_area("What the customer wrote (any language)", max_chars=400,
                            placeholder="e.g. AC still not cooling, he left in 20 minutes")
        quoted = billed = None
        if event != "cancelled" and st.checkbox("The final bill was higher than the quote"):
            q1, q2 = st.columns(2)
            quoted = int(q1.number_input("Quoted (₹)", min_value=0, value=int(paid)))
            billed = int(q2.number_input("Billed (₹)", min_value=0, value=int(paid) * 2))
            paid = billed
        b = Booking(service, "Rahul P.", "Today, 4:00 PM", int(paid), event=event, rating=rating,
                    text=text.strip(), late_min=late_min, cancel_min_before=cancel_before,
                    quoted=quoted, billed=billed)

    if st.session_state.get("bkey") != b.key():
        st.session_state.update(bkey=b.key(), flow=None, assessed=None, plan=None, msg=None, facts=None,
                                answers=[], choice=None, kind=None)
        log("booking", service=b.service, what_happened=b.event, rating=b.rating)

    # ---------------------------------------------------------- 2. booking card
    st.subheader("2. Your booking")
    with st.container(border=True):
        st.markdown(f"**{b.service}** with {b.pro}")
        line = f"{b.category} · {b.when} · paid {inr(b.paid)}"
        if b.quoted and b.billed:
            line += f" · quoted {inr(b.quoted)}, billed **{inr(b.billed)}**"
        st.caption(line)
        m1, m2, m3 = st.columns(3)
        m1.metric("Paid", inr(b.paid))
        m2.metric("Rating", f"{b.rating} of 5" if b.rating else "—")
        m3.metric("What happened", what_happened(b))
        if b.event == "cancelled":
            st.markdown(f"{b.pro} cancelled **{b.cancel_min_before} minutes** before the slot.")
        if b.text:
            st.markdown(f"> {b.text}")

    b1, b2 = st.columns(2)
    if b1.button("The professional cancels" if b.event == "cancelled" else "Rate the job"):
        st.session_state.update(flow="recover", choice=None, kind=None)
        log("tapped", button="rate or cancel")
    if b2.button("Ask about this booking"):
        st.session_state.update(flow="ask", choice=None, kind=None)
        log("tapped", button="ask")

    flow = st.session_state.get("flow")
    if flow:
        if st.session_state.get("assessed") is None:
            with st.spinner("Checking what went wrong..."):
                a = detect.assess(b, llm)
                p = remedy.plan(b, a)
                facts = remedy.message_facts(b, p)
                msg = message.write(b, p, facts, llm)
            st.session_state.update(assessed=a, plan=p, msg=msg, facts=facts)
            log("noticed", problem=a.type, severity=a.severity, route=a.route, label_mode=a.mode,
                model_prob=None if a.prob is None else round(a.prob, 2), message_mode=msg.mode)
        a, p, msg, facts = (st.session_state[k] for k in ("assessed", "plan", "msg", "facts"))

        st.divider()
        st.subheader("Make it right" if flow == "recover" else "Your booking, explained")

        st.markdown("**What UC noticed**")
        st.caption("Customers never see this part. It runs within seconds of the rating or the cancellation.")
        with st.container(border=True):
            n1, n2, n3 = st.columns(3)
            n1.metric("Problem", detect.SHORT[a.type])
            n2.metric("How serious", a.severity.capitalize())
            n3.metric("Likely cause", a.fault.capitalize())
            st.markdown(f"**{detect.TYPES[a.type]}.** Next: {detect.ROUTE_LABEL[a.route].lower()}.")
            if a.prob is not None:
                st.markdown(f"Model: something went wrong, **{a.prob:.0%} likely** "
                            f"(trained on {card.get('trained_on', 468)} posts from our research).")
            if a.evidence:
                st.markdown(f"Based on the customer's words: \"{a.evidence}\"")
            signals = detect.hard_signals(b)
            if signals:
                st.caption("Signals from the booking: " + "; ".join(signals) + ".")
            for n in a.notes:
                st.warning(n)
            show_checks(a.checks, MODE_LABEL[a.mode], a.model)

        route = p["route"]
        st.markdown("**What the customer sees**")
        if route == "none":
            st.success("Nothing went wrong, so the customer sees nothing extra and gets no offer. Happy customers "
                       "don't get spammed.")
        else:
            with st.container(border=True):
                st.markdown(f"**{message.TITLES[route]}**")
                st.markdown(msg.text)
                show_checks(msg.checks, MSG_LABEL[msg.mode], msg.model)

            st.markdown("**Ask anything about this booking**")
            st.caption("Try: \"When will I get my refund?\" · \"Will I pay a cancellation fee?\" · \"Is the redo "
                       "free?\" · \"Can I talk to someone?\"")
            with st.form("ask", clear_on_submit=True):
                q = st.text_input("Your question", label_visibility="collapsed",
                                  placeholder="Type your question and press Ask")
                asked = st.form_submit_button("Ask")
            if asked and q.strip():
                r = askmod.answer(q.strip(), p, facts)
                st.session_state.answers.insert(0, (q.strip(), r))
                log("asked", question=q.strip(), intent=r.intent,
                    checks_passed=sum(c["passed"] for c in r.checks), checks_total=len(r.checks))
            for question, r in st.session_state.get("answers", []):
                with st.container(border=True):
                    st.markdown(f"**You:** {question}")
                    st.markdown(r.text)
                    show_checks(r.checks, "Fixed answer, checked by code")

            # ------------------------------------------------------ options
            st.markdown("**Your options**")
            if route == "fix":
                st.caption("All four are always here. Talking to a person is never hidden.")
                o1, o2 = st.columns(2)
                tp = p["top_pro"]
                with o1:
                    st.markdown(f"**Free redo**  \n{tp['name']} ({tp['rating']}★, {tp['jobs']:,} jobs) redoes it "
                                f"within 48 hours. No visit fee.")
                    slot = st.selectbox("Slot", p["slots"], label_visibility="collapsed")
                    if st.button("Book free redo"):
                        choose(f"Free redo with {tp['name']}, {slot}", "redo")
                    st.markdown(f"**Full refund**  \n{inr(p['refund'])} back to the original payment in 3 to 5 "
                                f"working days.")
                    if st.button(f"Refund {inr(p['refund'])}"):
                        choose(f"Full refund of {inr(p['refund'])}", "refund")
                with o2:
                    st.markdown("**Talk to a person**  \nA case manager calls within 30 minutes, 8 AM to 10 PM.")
                    if st.button("Talk to a person"):
                        choose("Talk to a person", "person")
                    st.markdown("**It's fine now**  \nClose the case. The rating still counts.")
                    if st.button("Close the case"):
                        choose("Closed the case", "closed")
                if p["credit"]:
                    st.caption(f"{inr(p['credit'])} credit already added for the late start.")
            elif route == "rescue":
                st.caption("Cancellation fee waived automatically"
                           + (f" and {inr(p['credit'])} credit added for the short notice." if p["credit"] else ".")
                           + " Talking to a person is never hidden.")
                o1, o2 = st.columns(2)
                with o1:
                    for i, r in enumerate(p["replacements"]):
                        st.markdown(f"**{r['name']}** · {r['rating']}★ · {r['jobs']:,} jobs  \n{r['time']}")
                        if st.button(f"Confirm {r['name'].split()[0]}", key=f"rep{i}"):
                            choose(f"Replacement: {r['name']}, {r['time']}", "replacement")
                    st.markdown("**Talk to a person**  \nA case manager calls within 30 minutes.")
                    if st.button("Talk to a person"):
                        choose("Talk to a person", "person")
                with o2:
                    st.markdown("**Another day**  \nKeep the booking and pick a new slot.")
                    day = st.selectbox("Another day", remedy.redo_slots(), label_visibility="collapsed")
                    if st.button("Rebook for this slot"):
                        choose(f"Rebooked for {day}", "replacement")
                    st.markdown(f"**Cancel**  \nFull refund of {inr(p['refund'])}, no fee.")
                    if st.button("Cancel with full refund"):
                        choose(f"Cancelled with full refund of {inr(p['refund'])}", "refund")
            elif route == "credit":
                st.caption("All three are always here.")
                o1, o2 = st.columns(2)
                with o1:
                    st.markdown(f"**Keep the credit**  \n{inr(p['credit'])} added for the wait. The job was fine.")
                    if st.button("All good, thanks"):
                        choose("Kept the credit, job was fine", "credit")
                    st.markdown("**Free redo**  \nSomething wasn't done properly? A top-rated professional comes back.")
                    slot = st.selectbox("Slot", p["slots"], label_visibility="collapsed")
                    if st.button("Book free redo"):
                        choose(f"Free redo, {slot}", "redo")
                with o2:
                    st.markdown("**Talk to a person**  \nA case manager calls within 30 minutes.")
                    if st.button("Talk to a person"):
                        choose("Talk to a person", "person")
            elif route == "refund_diff":
                st.caption("Both are always here.")
                o1, o2 = st.columns(2)
                with o1:
                    st.markdown(f"**Refund the difference**  \n{inr(p['diff'])} back to the original payment in 3 to "
                                f"5 working days.")
                    if st.button(f"OK, refund {inr(p['diff'])}"):
                        choose(f"Refund of the difference, {inr(p['diff'])}", "refund")
                with o2:
                    st.markdown("**Talk to a person**  \nIf the bill is still wrong, a case manager calls within 30 "
                                "minutes.")
                    if st.button("Talk to a person"):
                        choose("Talk to a person", "person")
            elif route == "person":
                st.caption("No automatic offer here. A case manager stays with the case until it's closed"
                           + (f"; {b.pro} won't be sent to this customer again." if a.type == "behaviour" else "."))
                o1, o2 = st.columns(2)
                with o1:
                    st.markdown(f"**Call me now**  \nA case manager calls within {p['callback_min']} minutes, 8 AM to "
                                "10 PM.")
                    if st.button("Call me now"):
                        choose("Callback now", "person")
                with o2:
                    st.markdown("**Call me later today**  \nPick a time on the call-back screen.")
                    if st.button("Call me later today"):
                        choose("Callback later today", "person")

            # ------------------------------------------------------ after the choice
            choice, kind = st.session_state.get("choice"), st.session_state.get("kind")
            if choice:
                st.success(f"Prototype: nothing was changed. The customer chose: **{choice}**.")
                show_offer = kind in ("refund", "credit")
                if kind in ("redo", "replacement"):
                    fixed = st.radio(f"Two hours after the job is marked done, UC asks: {p['check']}",
                                     ["Yes, it's fixed", "Still not right"], index=None, horizontal=True,
                                     key=f"check_{st.session_state.bkey}_{choice}")
                    if fixed and st.session_state.get("logged_check") != (choice, fixed):
                        st.session_state.logged_check = (choice, fixed)
                        log("check-in", answer=fixed)
                    if fixed == "Yes, it's fixed":
                        show_offer = True
                    elif fixed == "Still not right":
                        st.warning(f"A person calls within {remedy.CALLBACK_MIN} minutes. No automatic offer on this "
                                   f"case until it's closed.")
                elif kind == "person":
                    st.info("The case is with a person now. An offer is sent only after the case is closed, never "
                            "before.")
                elif kind == "closed":
                    st.info("Case closed. No offer is sent, because nothing was fixed for the customer.")
                if show_offer:
                    o = remedy.offer(a, b)
                    with st.container(border=True):
                        st.markdown("**Thanks for giving us another go**")
                        st.markdown(f"{o['text']}.")
                        st.caption(o["why"])
                    if st.session_state.get("logged_offer") != choice:
                        st.session_state.logged_offer = choice
                        log("offer", offer=o["text"])
                fb = st.radio("If this happened to you, would you book Urban Company again in the next 3 months?",
                              ["Yes", "Maybe", "No"], index=None, horizontal=True,
                              key=f"fb_{st.session_state.bkey}_{choice}")
                if fb and st.session_state.get("logged_fb") != (choice, fb):
                    st.session_state.logged_fb = (choice, fb)
                    log("feedback", would_book_again=fb)

    with st.expander("Session log (for user tests)"):
        rows = st.session_state.get("log", [])
        if rows:
            df = pd.DataFrame(rows)
            st.dataframe(df, width="stretch", hide_index=True)
            st.download_button("Download this session as CSV", df.to_csv(index=False).encode("utf-8"),
                               file_name="make_it_right_session.csv", mime="text/csv")
        else:
            st.caption("Nothing yet.")
