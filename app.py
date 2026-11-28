"""Repeat Booking Discovery Engine - Urban Company (Streamlit dashboard).  streamlit run app.py"""
import json
import os

import altair as alt
import pandas as pd
import streamlit as st

from engine import analysis as A
from engine import ask as K
from engine.config import (CODEBOOK, CONTROLLABILITY, NS, PROJECT, RESEARCH_QUESTIONS,
                           SOURCE_LABELS, THEME_BRANCH)

st.set_page_config(page_title="Repeat Booking Discovery Engine · Urban Company", page_icon="🔎", layout="wide")
st.markdown("""<style>
.block-container{padding-top:1.6rem;max-width:1250px}
.gate{display:inline-block;padding:2px 10px;border-radius:12px;margin:2px 6px 2px 0;font-size:0.85rem;border:1px solid #888}
.pass{background:#e7f1fb;border-color:#2b6cb0;color:#1a365d}.fail{background:#fdecea;border-color:#b42318;color:#7a1a12}
.partial{background:#fff4e5;border-color:#b54708;color:#7a3306}
.quote{border-left:3px solid #2b6cb0;padding:2px 10px;margin:6px 0;color:inherit}
</style>""", unsafe_allow_html=True)

BLUE, ORANGE, GREY = "#2b6cb0", "#b54708", "#8b949e"
BRANCH_COLORS = {"Need arises": BLUE, "UC is chosen": "#7aa6d6", "Booking counts": ORANGE, "Other": GREY}
FIELD_TITLES = {f: spec["q"].split(": ", 1)[-1] for f, spec in CODEBOOK.items()}
SHORT = {"themes": "reason", "went_wrong": "something went wrong", "need_trigger": "trigger",
         "planning_mode": "planning", "expectation_after": "expects after", "turn_to_next": "turns to",
         "outside_app": "outside app", "unmet_need": "unmet need", "category": "category"}

st.title(PROJECT["title"])
st.caption(f"{PROJECT['team']} · {PROJECT['goal']}")
st.info(PROJECT["disclaimer"], icon="ℹ️")


# ------------------------------------------------------------------ data
def data_stamp():
    """Changes whenever a file in data/ changes, so new data is never served from cache."""
    return tuple(sorted((f, os.path.getmtime(os.path.join("data", f)), os.path.getsize(os.path.join("data", f)))
                        for f in os.listdir("data") if os.path.isfile(os.path.join("data", f))))


@st.cache_data(show_spinner=False)
def load_all(stamp):
    rec, coded, log, gset, golden = A.load()
    df = A.prepare(coded, rec, log.get("corrections"))
    return rec, df, log, gset, golden


rec, df_all, run_log, gset, golden = load_all(data_stamp())
passed = df_all[df_all["passed"] & df_all["in_scope"]]
if passed.empty:
    st.warning("No coded data yet. Run `python run.py all` locally, then commit data/.")
    st.stop()


def src_label(s):
    return SOURCE_LABELS.get(s, s)


def bar(df, x, y, title=None, color=BLUE, tooltip=None):
    if title:
        st.markdown(f"**{title}**")
    if df.empty:
        st.caption("No data in this lens.")
        return
    ch = alt.Chart(df).mark_bar(color=color).encode(
        x=alt.X(f"{x}:Q", title=None), y=alt.Y(f"{y}:N", sort="-x", title=None, axis=alt.Axis(labelLimit=340)),
        tooltip=tooltip or list(df.columns)).properties(height=max(120, 28 * len(df) + 30))
    st.altair_chart(ch, width="stretch")


def show_quotes(rows, k=3):
    for r in rows.head(k).itertuples():
        link = f" · <a href='{r.link}' target='_blank'>{r.record_id}</a>" if getattr(r, "link", "") else \
            f" · {r.record_id}"
        st.markdown(f"<div class='quote'>“{r.evidence_quote}”<br><small>{src_label(r.source)} · {r.group}"
                    f"{link}</small></div>", unsafe_allow_html=True)


# ------------------------------------------------------------------ sidebar lens
with st.sidebar:
    st.header("Lens")
    lens = st.radio("Posts included", ["All relevant feedback", "Customers only",
                                       "Core repeat evidence", "Nothing went wrong"],
                    help="Core repeat evidence = customer posts that state a return decision, "
                         "where they went instead, or a reason tied to booking again. "
                         "'Nothing went wrong' keeps posts where the booking went fine — the "
                         "silent-churn case the brief cares most about.")
    srcs = sorted(passed["source"].unique(), key=lambda s: -len(passed[passed["source"] == s]))
    pick_src = st.multiselect("Sources", srcs, default=srcs, format_func=src_label)
    cats = [c for c in CODEBOOK["category"]["values"] if c in set(passed["category"])]
    pick_cat = st.multiselect("Service category", cats, default=cats)

df = passed[passed["source"].isin(pick_src) & passed["category"].isin(pick_cat)]
if lens == "Customers only":
    df = df[df["speaker"] == "Customer"]
elif lens == "Core repeat evidence":
    df = df[df["core"]]
elif lens == "Nothing went wrong":
    df = df[df["nothing_wrong"]]

m = st.columns(5)
m[0].metric("Records collected", f"{len(rec):,}")
m[1].metric("Home-service candidates", f"{(rec['status'] == 'Candidate').sum():,}")
m[2].metric("AI-coded (passed gates)", f"{df_all['passed'].sum():,}")
m[3].metric("Core repeat evidence", f"{(df_all['passed'] & df_all['core']).sum():,}")
m[4].metric("In current lens", f"{len(df):,}")

tabs = st.tabs(["Opportunity areas", "Research questions", "Returners vs lost", "Segments",
                "Ask the engine", "Evidence explorer", "Quality & evals", "How it works"])

# ------------------------------------------------------------------ opportunities
with tabs[0]:
    st.subheader("Which unmet needs could move the 90-day repeat rate the most?")
    st.caption("Score = reach (how often the need appears) × closeness to a lost repeat (share of mentions from "
               "customers who won't book again, stopped, or went elsewhere) × nothing-went-wrong weight (share of "
               "mentions where the booking itself went fine) × controllability (can a customer-side product change "
               "act on it). Adjust the weights to test robustness.")
    c1, c2, c3 = st.columns(3)
    w_reach = c1.slider("Weight: reach", 0.0, 2.0, 1.0, 0.25)
    w_lost = c2.slider("Weight: closeness to lost repeat", 0.0, 2.0, 1.0, 0.25)
    w_nww = c3.slider("Weight: nothing went wrong", 0.0, 2.0, 0.5, 0.25)
    with st.expander("Controllability assumptions (PM judgement)"):
        control = {k: st.slider(k, 0.0, 1.0, float(v), 0.1, key=f"ctl_{k}") for k, v in CONTROLLABILITY.items()}
    opp = A.opportunity(df, w_reach, w_lost, w_nww, control)
    if opp.empty:
        st.caption("No needs in this lens.")
    else:
        table = pd.DataFrame({"Need": opp["need"], "Score index": opp["score"].round(0).astype(int),
                              "Mentions": opp["mentions"], "% lost the repeat": opp["lost_share"].round(0).astype(int),
                              "% nothing went wrong": opp["nothing_wrong_share"].round(0).astype(int),
                              "% came back": opp["returned_share"].round(0).astype(int),
                              "Top category": opp["top_category"]})
        bar(table[["Need", "Score index"]], "Score index", "Need")
        st.dataframe(table, hide_index=True, width="stretch")
        for r in opp.head(6).itertuples():
            flag = " · small sample" if r.mentions < 10 else ""
            with st.expander(f"{r.need} — {r.mentions} mentions, {r.lost_share:.0f}% lost the repeat{flag}"):
                a, b = st.columns(2)
                a.markdown("**Most common category**")
                a.write(r.top_category)
                b.markdown("**Came back / nothing went wrong**")
                b.write(f"{r.returned_share:.0f}% came back · {r.nothing_wrong_share:.0f}% nothing went wrong · "
                        f"controllability {r.controllability:.1f}")
                show_quotes(A.examples(df, "unmet_need", r.need))

    st.subheader("Where on the repeat-booking tree do the reasons sit?")
    st.caption("A repeat needs three things: a need arises → Urban Company is chosen → the booking counts (done, "
               "not cancelled, not a redo). Each reason a customer gives sits on one branch.")
    th = A.label_shares(df, "themes")
    if not th.empty:
        th["Branch"] = th["label"].map(lambda t: THEME_BRANCH.get(t, "Other"))
        th = th.rename(columns={"label": "Reason", "share": "% of posts", "count": "Posts"})
        th["% of posts"] = th["% of posts"].round(1)
        ch = alt.Chart(th).mark_bar().encode(
            x=alt.X("% of posts:Q", title=None),
            y=alt.Y("Reason:N", sort="-x", title=None, axis=alt.Axis(labelLimit=340)),
            color=alt.Color("Branch:N", scale=alt.Scale(domain=list(BRANCH_COLORS), range=list(BRANCH_COLORS.values())),
                            legend=alt.Legend(orient="top", title=None)),
            tooltip=["Reason", "Branch", "Posts", "% of posts"]).properties(height=max(120, 28 * len(th) + 60))
        st.altair_chart(ch, width="stretch")

# ------------------------------------------------------------------ questions
with tabs[1]:
    st.caption("Share = % of posts in this lens carrying that label. One post can carry several labels for list "
               "fields. 'Not stated' is excluded from charts but counted in the base.")
    for code, question, fields in RESEARCH_QUESTIONS:
        st.subheader(f"{code}: {question}")
        if not fields:
            st.caption("See the **Returners vs lost** tab." if code == "Q6" else "See the **Segments** tab.")
            continue
        cols = st.columns(len(fields))
        for col, f in zip(cols, fields):
            with col:
                sh = A.label_shares(df, f)
                d = pd.DataFrame({"Label": sh["label"], "% of posts": sh["share"].round(1), "n": sh["count"]}) \
                    if not sh.empty else pd.DataFrame(columns=["Label", "% of posts", "n"])
                bar(d, "% of posts", "Label", FIELD_TITLES[f])
                if not sh.empty:
                    with st.expander("Example quotes"):
                        for lab in sh["label"].head(4):
                            st.markdown(f"**{lab}**")
                            show_quotes(A.examples(df, f, lab), k=2)

# ------------------------------------------------------------------ compare
with tabs[2]:
    cmp, n_lost, n_ret = A.compare_groups(df)
    st.subheader("What separates customers who lost the repeat from customers who came back?")
    st.caption(f"Lost the repeat = won't book again, stopped using, or went to someone else (n={n_lost}). Came back = "
               f"booked again or says they will (n={n_ret}). Difference = percentage-point gap in how often each "
               "label appears. Small groups are flagged.")
    if cmp.empty or n_lost < 5 or n_ret < 5:
        st.caption("Not enough posts in both groups in this lens to compare.")
    else:
        d = cmp.copy()
        d["Label"] = d.apply(lambda r: f"{SHORT.get(r['field'], r['field'])}: {r['label']}", axis=1)
        d = d.rename(columns={"gap": "difference_pts", "lost_pct": "lost_share", "returned_pct": "came_back_share",
                              "small": "low_sample"})
        top = d.head(20)
        ch = alt.Chart(top).mark_bar().encode(
            x=alt.X("difference_pts:Q", title="Lost minus came back (pct points)"),
            y=alt.Y("Label:N", sort="-x", title=None, axis=alt.Axis(labelLimit=340)),
            color=alt.condition(alt.datum.difference_pts > 0, alt.value(ORANGE), alt.value(BLUE)),
            tooltip=["Label", "lost_share", "came_back_share", "n", "low_sample"]).properties(height=28 * len(top) + 50)
        st.altair_chart(ch, width="stretch")
        st.caption("Orange = more common among customers who lost the repeat; blue = more common among those who "
                   "came back.")
        st.dataframe(d.drop(columns=["field", "label"]).round(1), hide_index=True, width="stretch")

# ------------------------------------------------------------------ segments
with tabs[3]:
    st.caption("Only explicitly stated attributes are used; most posts don't state them, so groups are small.")
    seg_opts = {"Service category": "category", "City tier": "city_tier", "City": "city_norm",
                "Household": "household", "How they found Urban Company": "found_via", "Source": "source"}
    for name, seg in seg_opts.items():
        st.subheader(name)
        tab = A.segment_table(df, seg)
        if tab.empty:
            st.caption("Not enough explicit evidence.")
            continue
        if seg == "source":
            tab["segment"] = tab["segment"].map(src_label)
        st.dataframe(pd.DataFrame({
            "Group": tab["segment"], "n": tab["posts"], "Came back": tab["returned"], "Lost the repeat": tab["lost"],
            "% something went wrong": tab["something_went_wrong"].round(0), "Top reason": tab["top_reason"],
            "Top unmet need": tab["top_need"], "Small sample": tab["posts"].map(lambda n: "yes" if n < 10 else "")}),
            hide_index=True, width="stretch")

# ------------------------------------------------------------------ ask
with tabs[4]:
    st.subheader("Ask a research question")
    st.caption("Answers are generated only from matching posts, and pass four visible gates: scope (customer "
               "behaviour only), enough evidence, every claim cited with an exact quote, and numbers computed in "
               "code. If a gate fails you get the evidence, not an AI guess.")
    examples = ["Why do customers go to a local technician instead of rebooking?",
                "What do customers expect after the service is complete?",
                "Why do happy customers still not book again?",
                "Why do customers keep the professional's number and book directly?",
                "What makes customers stop after one AC service?",
                "What happens when a professional cancels at the last minute?"]
    ex = st.selectbox("Try an example or write your own", [""] + examples)
    q = st.text_input("Question", value=ex, max_chars=300)
    if st.button("Ask", type="primary") and q.strip():
        @st.cache_resource
        def _retriever(ids):
            return K.Retriever(df.set_index("record_id").loc[list(ids)].reset_index())
        retr = _retriever(tuple(df["record_id"]))
        try:
            from engine.llm import Gemini
            llm = Gemini(rpm=30)
        except Exception:
            llm = None
        with st.spinner("Retrieving evidence and checking the answer…"):
            res = K.answer(q, df, retr, llm)
        st.markdown(" ".join(f"<span class='gate {'pass' if ok else 'fail'}'>{name}: {'pass' if ok else 'fail'} — "
                             f"{note}</span>" for name, ok, note in res["gates"]), unsafe_allow_html=True)
        stx = res["stats"]
        if stx and stx.get("matching_posts"):
            n = stx["matching_posts"]
            (st.warning if n < 10 else st.info)(
                f"{n} matching posts: {stx['returned']} came back, {stx['lost']} lost the repeat, "
                f"{stx['nothing_wrong']} where nothing went wrong.", icon="📊")
        if res["claims"]:
            text_by = df.set_index("record_id")
            for c in res["claims"]:
                src = src_label(text_by.loc[c["record_id"], "source"]) if c["record_id"] in text_by.index else ""
                st.markdown(f"- {c['claim']}")
                st.caption(f"   ↳ {c['record_id']} · {src}: “{c['quote']}”")
        else:
            st.warning("No answer passed every gate, so here is the evidence instead of an AI guess.")
        if stx:
            with st.expander("Code-computed counts for the matched posts"):
                st.json(stx)
        if len(res["evidence"]):
            with st.expander(f"Matched evidence ({len(res['evidence'])} posts)", expanded=not res["claims"]):
                for r in res["evidence"].head(12).itertuples():
                    link = f" · [open]({r.link})" if getattr(r, "link", "") else ""
                    st.markdown(f"**{r.record_id}** · {src_label(r.source)} · {r.group}{link}  \n{r.text[:400]}")

# ------------------------------------------------------------------ explorer
with tabs[5]:
    c1, c2, c3 = st.columns(3)
    g_pick = c1.multiselect("Outcome", ["Returned", "Lost the repeat", "Unclear"])
    t_pick = c2.multiselect("Reason", list(CODEBOOK["themes"]["values"]))
    n_pick = c3.multiselect("Unmet need", list(CODEBOOK["unmet_need"]["values"]))
    text = st.text_input("Search text")
    ev = df
    if g_pick:
        ev = ev[ev["group"].isin(g_pick)]
    if t_pick:
        ev = ev[ev["theme_list"].map(lambda t: bool(set(t) & set(t_pick)))]
    if n_pick:
        ev = ev[ev["unmet_need"].isin(n_pick)]
    if text:
        ev = ev[ev["text"].str.contains(text, case=False, na=False, regex=False)]
    st.caption(f"{len(ev)} posts")
    fields = ["category", "return_status", "went_wrong", "themes", "need_trigger", "planning_mode",
              "expectation_after", "turn_to_next", "outside_app", "unmet_need", "household", "found_via"]
    for r in ev.head(150).itertuples():
        with st.expander(f"{r.record_id} · {src_label(r.source)} · {r.group} · {r.primary_theme}"):
            st.write(str(r.text)[:1500])
            st.caption(f"AI quote: “{r.evidence_quote}”")
            st.json({f: getattr(r, f) for f in fields if hasattr(r, f)}, expanded=False)
            if getattr(r, "link", ""):
                st.markdown(f"[Open original]({r.link})")
    st.download_button("Download these posts (CSV)", ev.drop(columns=["theme_list", "outside_list"]).to_csv(index=False),
                       "uc_evidence.csv", "text/csv")

# ------------------------------------------------------------------ quality
with tabs[6]:
    st.subheader("Gate results on every AI output")
    gc = df_all["gate_status"].value_counts()
    c = st.columns(4)
    c[0].metric("Passed first try", int(gc.get("passed_first", 0)))
    c[1].metric("Passed after one retry", int(gc.get("passed_retry", 0)))
    c[2].metric("Rejected (excluded)", int(gc.get("rejected", 0)))
    models = run_log.get("models", {})
    c[3].metric("Models used", ", ".join(sorted({str(v) for v in models.values()})) or "–")
    st.caption("Gates: allowed values only · quote must exist word-for-word in the post · labels must not "
               "contradict each other. One retry, then reject.")
    if run_log.get("corrections"):
        with st.expander(f"Researcher corrections to AI labels ({len(run_log['corrections'])})"):
            st.dataframe(pd.DataFrame(run_log["corrections"]), hide_index=True, width="stretch")
    rej = df_all[df_all["gate_status"] == "rejected"]
    if len(rej):
        with st.expander("Rejected outputs and why"):
            for r in rej.head(50).itertuples():
                st.write(r.record_id, r.gate_fails)
    st.subheader("Golden set: hand labels vs AI")
    gf = pd.DataFrame()
    if golden is not None and len(golden):
        gf, gr = A.golden_score(golden, df_all)
    if not gf.empty:
        st.metric("Field-level agreement", f"{gf['agreement'].mean():.0f}%",
                  help="Share of (post, field) pairs where AI matched the human label.")
        st.dataframe(gf.round(2), hide_index=True)
        for r in gr:
            if r["disagreements"]:
                with st.expander(f"{r['record_id']} · {src_label(r['source'])} · "
                                 f"{len(r['disagreements'])} disagreement(s)"):
                    st.json(r["disagreements"])
    else:
        n = len(gset) if gset is not None else 0
        st.caption(f"Golden-set report not generated yet: {n} posts were picked blind and stratified by source, and "
                   "are waiting for the researcher's hand labels (data/golden_labels.xlsx).")
        if os.path.exists("data/golden_set_to_label.xlsx"):
            with open("data/golden_set_to_label.xlsx", "rb") as fh:
                st.download_button("Download the golden-set template (.xlsx)", fh.read(), "golden_set_to_label.xlsx")
    if os.path.exists("data/seed/freetext_mapping.json"):
        with st.expander("Audit: how the n8n run's free-text answers were grouped into codebook values"):
            mp = json.load(open("data/seed/freetext_mapping.json", encoding="utf-8"))
            fld = st.selectbox("Field", list(mp))
            st.dataframe(pd.DataFrame(list(mp[fld].items()), columns=["n8n answer", "codebook value"]),
                         hide_index=True, width="stretch")
    with st.expander("Classification run log"):
        st.json(run_log)

# ------------------------------------------------------------------ how
with tabs[7]:
    seed = run_log.get("seed", {})
    st.markdown(f"""
**Pipeline** (code: `run.py`)

1. **Collect** public feedback: Play Store and App Store reviews of the Urban Company app, Reddit threads (found
   through Google), Google Search results (review and complaint sites, Quora, blogs) and YouTube comments on Urban
   Company videos. India only. Authors are stored only as one-way hashes; phone numbers and e-mails are masked.
2. **Prefilter** (code, no AI): dedupe, drop posts under 25 characters or older than 365 days, exclude InstaHelp
   and posts about other countries, keep posts about home or beauty services.
3. **AI coding** (Gemini, temperature 0): every candidate post is labelled against a {len(CODEBOOK)}-field codebook
   mapped to the brief's questions: return status, something went wrong, reasons, need trigger, planning,
   expectation after the job, who they turn to next, what they do outside the app, unmet need, household, how they
   found UC — plus a word-for-word evidence quote.
4. **Quality gates on every output**: allowed values only, an exact supporting quote from the post, and logical
   consistency. Failures get one retry, then are rejected and excluded.
5. **Analysis in code**: label shares, returners vs lost comparison, segment splits, the repeat-booking tree and an
   opportunity score per unmet need. No number is produced by the LLM.
6. **Validation**: a blind, source-stratified golden set of 20 posts hand-labelled by the researcher; agreement
   and kappa per field are reported in *Quality & evals*.
7. **Ask the engine**: grounded Q&A with four visible gates and safe fallbacks.

**Metric**: {PROJECT['metric']}

**Limits**: public feedback over-represents complaints and very happy customers, and silent churners rarely post;
household, city and how they found UC are rarely stated; post dates are not booking dates, so this cannot measure
the 90-day repeat rate itself — it ranks where to look, which interviews and booking data then validate.
{seed.get('sample_note', '')}
""")
    st.subheader("Collection funnel by source")
    fun = (rec.assign(source=rec["source"].map(src_label)).groupby(["source", "status"]).size()
           .unstack(fill_value=0))
    fun.insert(0, "collected", fun.sum(axis=1))
    coded_by = df_all.assign(source=df_all["source"].map(src_label)).groupby("source").agg(
        coded=("record_id", "size"), passed_gates=("passed", "sum"), core=("core", "sum"))
    st.dataframe(fun.join(coded_by).fillna(0).astype(int).sort_values("collected", ascending=False),
                 width="stretch")
