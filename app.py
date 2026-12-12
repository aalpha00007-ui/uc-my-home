"""Urban Company repeat-booking discovery dashboard.

Start it with:  streamlit run app.py
Reads the labelled posts in data/ (built by run.py) and shows what they say about booking again within 90 days.
"""
import json
import os

import altair as alt
import pandas as pd
import streamlit as st

import importlib

from engine import analysis as A
from engine import ask as K
from engine import label as _label

# Streamlit Cloud keeps the engine modules it loaded when the app started; reload any that are older than this code.
for _module, _needs in ((A, "golden_posts"), (_label, "RETRY_AT_END")):
    if not hasattr(_module, _needs):
        importlib.reload(_module)
from engine.config import (CODEBOOK, CONTROLLABILITY, IN_BOUNDS, PROJECT, RESEARCH_QUESTIONS,
                           SOURCE_LABELS, THEME_BRANCH)

st.set_page_config(page_title="Repeat Booking Discovery Engine · Urban Company", page_icon="🔎", layout="wide")

# Colours used across every chart: blue for "came back" and neutral bars, amber for "lost the repeat".
UC_BLUE, UC_AMBER, MUTED = "#3b7dd8", "#c2650a", "#94a3b8"
TREE_COLOURS = {"Need arises": UC_BLUE, "UC is chosen": "#8db4e8", "Booking counts": UC_AMBER, "Other": MUTED}
QUESTION_OF = {f: spec["q"].split(": ", 1)[-1] for f, spec in CODEBOOK.items()}
FIELD_NAME = {"themes": "reason", "went_wrong": "something went wrong", "need_trigger": "trigger",
              "planning_mode": "planning", "expectation_after": "expects after", "turn_to_next": "turns to",
              "outside_app": "outside app", "unmet_need": "unmet need", "category": "category"}

st.markdown(
    "<style>"
    "div.block-container{max-width:1200px;padding-top:2rem}"
    ".uc-check{display:inline-block;margin:3px 8px 3px 0;padding:3px 11px;border-radius:999px;font-size:.84rem}"
    ".uc-check.ok{background:#dbeafe;color:#1e3a8a}"
    ".uc-check.no{background:#fee4e2;color:#7a271a}"
    ".uc-post{border-left:4px solid #3b7dd8;margin:8px 0;padding:4px 12px}"
    ".uc-post small{opacity:.75}"
    "</style>", unsafe_allow_html=True)



def golden_rerun_page():
    """Hidden page (?rerun=golden): label the 20 golden posts again with the current instructions in
    engine/label.py, using this app's Gemini key, and show the result so it can be saved as data/golden_rerun.csv.
    The last result is kept on the server (/tmp), so a dropped connection doesn't lose it; nothing goes to the repo."""
    from engine import golden as G
    keep = "/tmp/golden_rerun.csv"
    st.title("Re-run the AI on the golden set")
    st.caption("Labels the 20 golden posts again with the current instructions (engine/label.py) and compares them "
               "with my checked labels. Nothing is saved to the repo by this page.")
    records, _, _, _, gl = A.load()
    if st.button("Run now (a few Gemini calls, can take several minutes)", type="primary"):
        with st.status("Labelling the 20 golden posts…") as box:
            out = G.rerun(records, gl, log=box.write)
        if out.empty:
            st.error("Gemini returned nothing. Try again in a minute.")
            st.stop()
        out.to_csv(keep, index=False)
    if not os.path.exists(keep):
        st.stop()
    out = pd.read_csv(keep, dtype=str, keep_default_na=False)
    st.caption(f"Last run: {out['run_id'].iloc[0]} · {len(out)} of {len(gl)} posts labelled")
    cases = A.golden_cases(gl, A.prepare(out, records))
    wrong = cases[~cases["pass"]]
    s, n = A.golden_summary(cases), cases["record_id"].nunique()
    c = st.columns(4)
    c[0].metric("Cases passed", f"{s['cases_passed']} of {n}")
    c[1].metric("Right behaviour", f"{s['right_behaviour']} of {n}")
    c[2].metric("All checks passed", f"{s['all_checks']} of {n}")
    c[3].metric("Answers that agree", f"{s['agree']} of {s['answers']}")
    st.caption(f"Model: {', '.join(sorted(set(out['model'])))} · gate results: "
               f"{out['gate_status'].value_counts().to_dict()}")
    st.dataframe(wrong[["id", "record_id", "field", "expected", "got"]], hide_index=True, width="stretch")
    st.download_button("Download golden_rerun.csv", out.to_csv(index=False), "golden_rerun.csv")
    st.code(out.to_csv(index=False), language="text")
    st.stop()


RELABEL_CACHE = "/tmp/relabel_all.jsonl"
RELABEL_MODEL = "gemini-3.6-flash"   # the model the current instructions were tested with on the golden set


@st.cache_resource
def relabel_job():
    """One background job per server, so the labelling keeps going if the page is closed or reloaded."""
    return {"thread": None, "log": []}


def relabel_page():
    """Hidden page (?relabel=all): label the same 892 posts again with the current instructions in engine/label.py,
    using this app's Gemini key and one model only (RELABEL_MODEL, the model the instructions were tested with on the
    golden set). The free key allows 20 calls per model per day, so 60 posts go in each call, posts that fail a check
    are retried together after the last batch, and when the day's quota runs out the job waits for Google's reset
    (midnight Pacific) and carries on.
    It runs in the background and saves every label as it comes (/tmp), so it can resume.
    When done, the labels are shown in a compact form (codebook positions, quotes as character positions in the
    post) to copy into data/coded.csv. Nothing is saved to the repo by this page."""
    import sys
    import threading
    import requests
    import engine.label as LB
    from engine import llm as L
    from engine.config import CODEBOOK as CB
    from engine.label import _load_cache, label_records, stamp
    workers, model = 1, RELABEL_MODEL
    caches = [RELABEL_CACHE] + [RELABEL_CACHE.replace(".jsonl", f"_{k}.jsonl") for k in range(workers)]
    st.title("Label the 892 posts again with the current instructions")
    records, coded, _, _, _ = A.load()
    posts = records[records["record_id"].isin(coded["record_id"])]
    if not hasattr(L.Gemini, "_unguarded_json"):   # a Stop switch for the background job: no more calls once set
        L.Gemini._unguarded_json = L.Gemini.json

        def guarded(self, *a, **k):
            if getattr(L, "STOP", False):
                raise RuntimeError("stopped")
            return L.Gemini._unguarded_json(self, *a, **k)
        L.Gemini.json = guarded
    job = relabel_job()
    job.setdefault("threads", [])
    done = {}
    for path in caches:
        done.update({rid: row for rid, row in _load_cache(path).items() if row.get("model") == model})
    done = {rid: row for rid, row in done.items() if row.get("gate_status") != "pending"}   # waiting for the retry
    running = any(t.is_alive() for t in job["threads"] + ([job["thread"]] if job["thread"] else []))
    if not running:
        L.STOP = False
    st.caption(f"{len(done)} of {len(posts)} posts labelled with {model} · {'running' if running else 'not running'}")
    if running and st.button("Stop"):
        L.STOP = True

        def stopped(*a, **k):
            raise RuntimeError("stopped")
        for frame in sys._current_frames().values():   # also reaches a job started before the code reloaded
            while frame is not None:
                if frame.f_code.co_name == "label_records" and "llm" in frame.f_locals:
                    frame.f_locals["llm"].json = stopped
                for value in list(frame.f_locals.values()):   # an older copy of engine.llm held by the job
                    if getattr(value, "__name__", "") == "engine.llm":
                        value.STOP = True
                frame = frame.f_back
        job["log"].append("stop asked")
    if st.button("Check the Gemini quota"):
        g, out = L.Gemini(), []
        for m in g.models[:6]:
            r = requests.post(L.API.format(model=m), params={"key": g.key}, timeout=30,
                              json={"contents": [{"role": "user", "parts": [{"text": "Reply OK"}]}]})
            why = ""
            if r.status_code != 200:
                try:
                    e = r.json().get("error", {})
                    why = e.get("message", "")[:240]
                    for d in e.get("details", []):
                        for v in d.get("violations", []):
                            why += f" | {v.get('quotaId')} limit {v.get('quotaValue')}"
                        if d.get("retryDelay"):
                            why += f" | retry in {d['retryDelay']}"
                except ValueError:
                    why = r.text[:200]
            out.append(f"{m}: HTTP {r.status_code} {why}")
        st.code("\n".join(out), language="text")
    if not running and len(done) < len(posts) and st.button("Start or resume", type="primary"):
        run_id = next(iter(done.values()))["run_id"] if done else stamp() + "_relabel"
        size = int(st.query_params.get("batch", 60))
        todo = posts[~posts["record_id"].isin(done)]

        class OneModel(L.Gemini):                       # every label from the same model, no fallback
            def __init__(self, *a, **k):
                super().__init__(*a, **{**k, "timeout": 360})   # a batch of 55-60 posts takes a few minutes
                self._models = [model]

            def json(self, *a, **k):                    # each call counts against the daily quota: 2 tries at most
                return super().json(*a, **{**k, "max_tries": 2})
        LB.Gemini = OneModel

        def work(k):
            import time
            from datetime import datetime, timedelta, timezone
            mine, failed = todo.iloc[k::workers], {"in_a_row": 0}

            def note(msg):
                job["log"].append(f"[{k + 1}] {msg}")
                if "HTTP 429" in msg and failed.get("429") is None:   # maybe the per-minute limit: wait a minute
                    failed["429"] = True
                    time.sleep(70)
                    return
                if "HTTP 429" in msg:                   # twice in a row: the day's quota is used up, wait for the reset
                    failed.pop("429", None)
                    now = datetime.now(timezone.utc)
                    reset = (now + timedelta(days=1 if now.hour >= 8 else 0)).replace(hour=8, minute=5, second=0)
                    job["log"].append(f"[{k + 1}] daily quota used up; waiting until "
                                      f"{(reset + timedelta(hours=5, minutes=30)):%d %b %H:%M} IST")
                    while datetime.now(timezone.utc) < reset and not L.STOP:
                        time.sleep(60)
                    failed["in_a_row"] = 0
                    return
                if "coded" in msg:                      # a batch went through
                    failed.pop("429", None)
                failed["in_a_row"] = failed["in_a_row"] + 1 if "failed:" in msg else 0   # a call that failed
                if failed["in_a_row"] >= 3:             # something else is wrong: stop instead of retrying for hours
                    L.STOP = True

            for n in range(1, 11):                      # posts a busy model dropped are tried again
                if L.STOP:
                    break
                got = label_records(mine, run_id, batch_size=size, rpm=5, log=note, cache=caches[k + 1],
                                    retry_at_end=True)
                if len(got) >= len(mine):
                    break
            job["log"].append(f"[{k + 1}] " + ("stopped" if L.STOP else "finished"))

        job["threads"] = [threading.Thread(target=work, args=(k,), daemon=True) for k in range(workers)]
        for t in job["threads"]:
            t.start()
        st.rerun()
    if done:
        rows = pd.DataFrame(list(done.values()))
        st.caption(f"Gate results: {rows['gate_status'].value_counts().to_dict()} · run: {rows['run_id'].iloc[0]}")
        every = {}
        for path in caches:
            every.update(_load_cache(path))
        allrows = pd.DataFrame(list(every.values()))
        firsts = pd.concat([allrows.loc[allrows["gate_status"] == "passed_retry", "gate_fails"],
                            allrows.get("first_fails", pd.Series(dtype=str)).dropna()])
        why = firsts.astype(str).str.split("; ").explode().str.slice(0, 70)
        st.caption("Why posts failed a check the first time: " +
                   str(why[why != ""].value_counts().head(8).to_dict()))
        rej = allrows[allrows["gate_status"] == "rejected"]
        if len(rej):
            st.caption("Rejected, final reason: " +
                       str(rej["gate_fails"].astype(str).str.slice(0, 70).value_counts().head(8).to_dict()) +
                       " · by source: " + str(rej["record_id"].str.split("_").str[0].value_counts().to_dict()))
    st.code("\n".join(job["log"][-15:]) or "no log yet", language="text")
    st.button("Refresh")
    if st.query_params.get("all"):          # every post's latest label, including ones still waiting for a retry
        done = {}
        for path in caches:
            done.update({rid: row for rid, row in _load_cache(path).items() if row.get("model") == model})
    if len(done) < len(posts):
        st.stop()
    # compact export: one JSON line per post, in records order
    text_of = dict(zip(posts["record_id"], posts["text"]))
    fields = list(CB)

    def code(field, value):
        values = CB[field]["values"]
        if CB[field].get("multi"):
            return "+".join(str(values.index(v)) for v in str(value).split(" | ") if v in values)
        return str(values.index(value)) if value in values else "?"

    import hashlib
    reasons = {"G1 themes: empty": "T", "G1 outside_app: empty": "O",
               "G2 evidence_quote is not word-for-word in the post": "Q", "missing from model output": "M"}

    def fails(text):                         # failure reasons as letters; anything else in full after "|"
        out = []
        for part in [f for f in str(text or "").split("; ") if f]:
            out.append(reasons.get(part, "|" + part))
        return "".join(out)

    lines = []
    for i, rid in enumerate(posts["record_id"]):
        r = done[rid]
        q = str(r.get("evidence_quote", "") or "")
        at = text_of[rid].find(q) if q else -1
        quote = f"{at}-{at + len(q)}" if q and at >= 0 else ("~" + q.replace("\t", " ") if q else "")
        status = "FRXP"[["passed_first", "passed_retry", "rejected", "pending"].index(r["gate_status"])]
        city = str(r.get("city", "") or "").replace("¦", " ")
        lines.append("¦".join([status, ",".join(code(f, r.get(f, "")) for f in fields), quote.replace("¦", " "),
                               "_" if city == "Not stated" else city, fails(r.get("gate_fails")),
                               fails(r.get("first_fails"))]).rstrip("¦"))
    part, size = int(st.query_params.get("part", 1)), 300
    chunk = "\n".join(lines[(part - 1) * size: part * size])
    st.caption(f"Part {part} of {-(-len(lines) // size)} · rows {(part - 1) * size}-{min(part * size, len(lines)) - 1} · "
               f"sha256 {hashlib.sha256(chunk.encode()).hexdigest()[:16]} · fields: {','.join(fields)} · "
               f"model: {model} · ids: {hashlib.sha256('|'.join(posts['record_id']).encode()).hexdigest()[:16]}")
    st.code(chunk, language="text")
    st.stop()


if st.query_params.get("rerun") == "golden":
    golden_rerun_page()
if st.query_params.get("relabel") == "all":
    relabel_page()

st.title(PROJECT["title"])
st.caption(f"{PROJECT['team']} · {PROJECT['goal']}")
st.info(PROJECT["disclaimer"], icon="ℹ️")


# ================================================================== data
def data_version():
    """A fingerprint of every file in data/, so a new run is never hidden behind the cache."""
    folder = "data"
    return tuple(sorted((name, os.path.getmtime(os.path.join(folder, name)), os.path.getsize(os.path.join(folder, name)))
                        for name in os.listdir(folder) if os.path.isfile(os.path.join(folder, name))))


@st.cache_data(show_spinner="Loading the labelled posts...")
def read_everything(version):
    records, coded, run_info, golden_pick, golden_labels = A.load()
    posts = A.prepare(coded, records, run_info.get("corrections"))
    rerun = os.path.join("data", "golden_rerun.csv")   # the latest golden-set run, also shown in My Home
    golden_rerun = (A.prepare(pd.read_csv(rerun, dtype=str, keep_default_na=False), records,
                              run_info.get("corrections")) if os.path.exists(rerun) else None)
    return records, posts, run_info, golden_pick, golden_labels, golden_rerun


rec, df_all, run_log, gset, golden, golden_rerun = read_everything(data_version())
usable = df_all[df_all["passed"] & df_all["in_scope"]]
if usable.empty:
    st.warning("There are no labelled posts yet. Run `python run.py all` on your laptop and commit the data folder.")
    st.stop()


def source_name(code):
    return SOURCE_LABELS.get(code, code)


def ranked_bars(data: pd.DataFrame, value: str, label: str, heading: str | None = None, colour: str = UC_BLUE):
    """Horizontal bars, biggest first, with every label readable."""
    if heading:
        st.markdown(f"**{heading}**")
    if data.empty:
        st.caption("Nothing to show with these filters.")
        return
    data = data.sort_values(value, ascending=False)
    chart = (alt.Chart(data)
             .mark_bar(color=colour, cornerRadiusEnd=3)
             .encode(y=alt.Y(f"{label}:N", sort=None, title=None, axis=alt.Axis(labelLimit=320)),
                     x=alt.X(f"{value}:Q", title=None),
                     tooltip=[alt.Tooltip(c) for c in data.columns])
             .properties(height=26 * len(data) + 40))
    st.altair_chart(chart, width="stretch")


def evidence(posts: pd.DataFrame, k: int = 3):
    for row in posts.head(k).itertuples():
        where = f"<a href='{row.link}' target='_blank'>{row.record_id}</a>" if getattr(row, "link", "") else row.record_id
        st.markdown(f"<div class='uc-post'>“{row.evidence_quote}”<br>"
                    f"<small>{source_name(row.source)} · {row.group} · {where}</small></div>", unsafe_allow_html=True)


# ================================================================== filters
with st.sidebar:
    st.header("Filter the posts")
    lens = st.radio("Posts included", ["All relevant feedback", "Customers only",
                                       "Core repeat evidence", "Nothing went wrong"],
                    help="Core repeat evidence: customer posts that say whether they booked again, where they went "
                         "instead, or a reason tied to booking again. Nothing went wrong: posts where the booking "
                         "itself was fine, the quiet churn the brief cares most about.")
    by_size = sorted(usable["source"].unique(), key=lambda s: -(usable["source"] == s).sum())
    pick_src = st.multiselect("Sources", by_size, default=by_size, format_func=source_name)
    cats = [c for c in CODEBOOK["category"]["values"] if c in set(usable["category"])]
    pick_cat = st.multiselect("Service category", cats, default=cats)

df = usable[usable["source"].isin(pick_src) & usable["category"].isin(pick_cat)]
if lens == "Customers only":
    df = df[df["speaker"] == "Customer"]
elif lens == "Core repeat evidence":
    df = df[df["core"]]
elif lens == "Nothing went wrong":
    df = df[df["nothing_wrong"]]

top = st.columns(5)
top[0].metric("Unique posts collected", f"{len(rec):,}", help="After removing repeats from the 5,087 posts the n8n run collected")
top[1].metric("Home-service candidates", f"{(rec['status'] == 'Candidate').sum():,}")
top[2].metric("Labelled by AI and checked", f"{df_all['passed'].sum():,}")
top[3].metric("Core repeat evidence", f"{(df_all['passed'] & df_all['core']).sum():,}")
top[4].metric("Shown with these filters", f"{len(df):,}")

t_act, t_rq, t_cmp, t_seg, t_ask, t_browse, t_quality, t_method = st.tabs(
    ["Where to act", "Research questions", "Came back vs lost", "Segments", "Ask the data", "Browse posts",
     "Quality checks", "Method"])

# ================================================================== where to act
with t_act:
    st.subheader("Which unmet needs could move the 90-day repeat rate the most?")
    st.caption("Each need gets a score from four parts multiplied together: how often it comes up, how often it comes "
               "from customers who lost the repeat, how often the booking itself went fine, and how much a "
               "customer-side product change could fix it. Move the sliders to see whether the ranking holds.")
    s1, s2, s3 = st.columns(3)
    w_reach = s1.slider("Reach", 0.0, 2.0, 1.0, 0.25)
    w_lost = s2.slider("Link to a lost repeat", 0.0, 2.0, 1.0, 0.25)
    w_nww = s3.slider("Nothing went wrong", 0.0, 2.0, 0.5, 0.25)
    with st.expander("How much could a product change fix each need? (my judgement, editable)"):
        control = {need: st.slider(need, 0.0, 1.0, float(v), 0.1, key=f"fix_{need}")
                   for need, v in CONTROLLABILITY.items()}
    in_bounds_only = st.checkbox("Only needs a customer-side change can address (the brief rules out price changes, "
                                 "offers and changes to how professionals are managed)", value=False)
    opp = A.opportunity(df, w_reach, w_lost, w_nww, control)
    if not opp.empty:
        opp["bounds"] = opp["need"].map(lambda n: IN_BOUNDS.get(n, (True, "Customer-side"))[1])
        if in_bounds_only:
            opp = opp[opp["need"].map(lambda n: IN_BOUNDS.get(n, (True, ""))[0])].reset_index(drop=True)
    if opp.empty:
        st.caption("No unmet needs with these filters.")
    else:
        ranking = pd.DataFrame({
            "Unmet need": opp["need"], "Score (top = 100)": opp["score"].round(0).astype(int),
            "Posts": opp["mentions"], "Lost the repeat %": opp["lost_share"].round(0).astype(int),
            "Nothing went wrong %": opp["nothing_wrong_share"].round(0).astype(int),
            "Came back %": opp["returned_share"].round(0).astype(int), "Most common category": opp["top_category"],
            "Within the brief's rules?": opp["bounds"]})
        ranked_bars(ranking[["Unmet need", "Score (top = 100)"]], "Score (top = 100)", "Unmet need")
        st.dataframe(ranking, hide_index=True, width="stretch")
        for row in opp.head(6).itertuples():
            thin = " · fewer than 10 posts" if row.mentions < 10 else ""
            with st.expander(f"{row.need}: {row.mentions} posts, {row.lost_share:.0f}% lost the repeat{thin}"):
                left, right = st.columns(2)
                left.markdown(f"**Most common category:** {row.top_category}")
                right.markdown(f"**Came back:** {row.returned_share:.0f}% · **nothing went wrong:** "
                               f"{row.nothing_wrong_share:.0f}% · **fixability:** {row.controllability:.1f}")
                evidence(A.examples(df, "unmet_need", row.need))

        st.caption("The top-scoring needs come mostly from complaint posts and sit with pricing, operations or "
                   "professionals, which the brief rules out. 'Know when the same service is due again' scores lowest "
                   "only because 2 posts mention it: people who quietly don't come back don't write reviews. The "
                   "screener survey checks this directly.")

    st.subheader("When the next need comes up, where do customers go?")
    st.caption("Customer posts only. Each chart counts only the posts that say it, so the bases differ.")
    cust = df[df["speaker"] == "Customer"]
    n1, n2, n3 = st.columns(3)
    for col, field, title in ((n1, "turn_to_next", "Who they turn to next"),
                              (n2, "need_trigger", "What set off the need"),
                              (n3, "planning_mode", "Planned or reactive")):
        shares = A.label_shares(cust, field)
        with col:
            base = int(shares["count"].sum()) if not shares.empty else 0
            st.markdown(f"**{title}** · {base} posts")
            for row in shares.head(6).itertuples():
                pct = row.count / base * 100 if base else 0
                st.markdown(f"<div style='font-size:.9rem'>{row.label}: <b>{row.count}</b> ({pct:.0f}%)</div>",
                            unsafe_allow_html=True)

    st.subheader("Where on the repeat-booking tree do the reasons sit?")
    st.caption("Booking again takes three things in a row: a need comes up, the customer picks Urban Company, and "
               "the booking counts (done, not cancelled, not a redo). Every reason sits on one of these branches.")
    reasons = A.label_shares(df, "themes")
    if not reasons.empty:
        reasons = pd.DataFrame({"Reason": reasons["label"], "Share of posts %": reasons["share"].round(1),
                                "Posts": reasons["count"],
                                "Branch": reasons["label"].map(lambda t: THEME_BRANCH.get(t, "Other"))})
        tree = (alt.Chart(reasons).mark_bar(cornerRadiusEnd=3)
                .encode(y=alt.Y("Reason:N", sort="-x", title=None, axis=alt.Axis(labelLimit=320)),
                        x=alt.X("Share of posts %:Q", title=None),
                        color=alt.Color("Branch:N", title=None, legend=alt.Legend(orient="top"),
                                        scale=alt.Scale(domain=list(TREE_COLOURS), range=list(TREE_COLOURS.values()))),
                        tooltip=["Reason", "Branch", "Posts", "Share of posts %"])
                .properties(height=26 * len(reasons) + 70))
        st.altair_chart(tree, width="stretch")

# ================================================================== research questions
with t_rq:
    st.caption("Each bar is the share of posts (with these filters) that carry the label. A post can carry more than "
               "one label on list questions. Posts that don't say are left out of the bars but stay in the base.")
    for code, question, fields in RESEARCH_QUESTIONS:
        st.subheader(f"{code}: {question}")
        if not fields:
            st.caption("Answered in the **Came back vs lost** tab." if code == "Q6" else
                       "Answered in the **Segments** tab.")
            continue
        for column, field in zip(st.columns(len(fields)), fields):
            with column:
                shares = A.label_shares(df, field)
                table = pd.DataFrame({"Label": shares["label"], "Share of posts %": shares["share"].round(1),
                                      "Posts": shares["count"]}) if not shares.empty else pd.DataFrame()
                ranked_bars(table, "Share of posts %", "Label", QUESTION_OF[field])
                if not shares.empty:
                    with st.expander("In their words"):
                        for lab in shares["label"].head(4):
                            st.markdown(f"**{lab}**")
                            evidence(A.examples(df, field, lab), k=2)

# ================================================================== came back vs lost
with t_cmp:
    gaps, n_lost, n_back = A.compare_groups(df)
    st.subheader("What separates customers who lost the repeat from customers who came back?")
    st.caption(f"Lost the repeat: won't book again, stopped, or went to someone else ({n_lost} posts). Came back: "
               f"booked again or say they will ({n_back} posts). Each bar is the gap, in percentage points, between "
               "how often a label shows up in the two groups.")
    if gaps.empty or n_lost < 5 or n_back < 5:
        st.caption("Too few posts in one of the groups to compare with these filters.")
    else:
        gaps = gaps.assign(Label=gaps.apply(lambda r: f"{FIELD_NAME.get(r['field'], r['field'])}: {r['label']}",
                                            axis=1))
        gaps = gaps.rename(columns={"gap": "Gap (pts)", "lost_pct": "Lost %", "returned_pct": "Came back %",
                                    "small": "Under 8 posts"})
        shown = gaps.head(20)
        diverging = (alt.Chart(shown).mark_bar(cornerRadiusEnd=3)
                     .encode(y=alt.Y("Label:N", sort="-x", title=None, axis=alt.Axis(labelLimit=320)),
                             x=alt.X("Gap (pts):Q", title="Lost minus came back (percentage points)"),
                             color=alt.condition("datum['Gap (pts)'] > 0", alt.value(UC_AMBER), alt.value(UC_BLUE)),
                             tooltip=["Label", "Lost %", "Came back %", "n", "Under 8 posts"])
                     .properties(height=26 * len(shown) + 60))
        st.altair_chart(diverging, width="stretch")
        st.caption("Amber: more common among customers who lost the repeat. Blue: more common among those who came "
                   "back.")
        st.dataframe(gaps.drop(columns=["field", "label"]).round(1), hide_index=True, width="stretch")

# ================================================================== segments
with t_seg:
    st.caption("Only what a post says outright is used, and most posts don't say, so many groups are small.")
    for heading, column in {"Service category": "category", "City tier": "city_tier", "City": "city_norm",
                            "Household": "household", "How they found Urban Company": "found_via",
                            "Source": "source"}.items():
        st.subheader(heading)
        groups = A.segment_table(df, column)
        if groups.empty:
            st.caption("Too few posts say this.")
            continue
        names = groups["segment"].map(source_name) if column == "source" else groups["segment"]
        st.dataframe(pd.DataFrame({
            heading: names, "Posts": groups["posts"], "Came back": groups["returned"],
            "Lost the repeat": groups["lost"], "Something went wrong %": groups["something_went_wrong"].round(0),
            "Top reason": groups["top_reason"], "Top unmet need": groups["top_need"],
            "Under 10 posts": groups["posts"].lt(10)}), hide_index=True, width="stretch")

# ================================================================== ask the data
with t_ask:
    st.subheader("Ask the data a question")
    st.caption("The answer only uses posts that match your question and your filters. Before it's shown it has to "
               "pass four checks: the question is about customer behaviour, there are enough posts, each point quotes "
               "a post word for word, and every number is counted by code. If a check fails, you see the posts "
               "instead of a guess.")
    starters = ["Why do customers go to a local technician instead of rebooking?",
                "What do customers expect after the service is complete?",
                "Why do happy customers still not book again?",
                "Why do customers keep the professional's number and book directly?",
                "What makes customers stop after one AC service?",
                "What happens when a professional cancels at the last minute?"]
    starter = st.selectbox("Pick an example (optional)", ["—"] + starters)
    question = st.text_input("Your question", value="" if starter == "—" else starter, max_chars=300)
    if st.button("Get answer", type="primary") and question.strip():
        @st.cache_resource
        def index_for(ids):
            return K.Retriever(df.set_index("record_id").loc[list(ids)].reset_index())
        index = index_for(tuple(df["record_id"]))
        try:
            from engine.llm import Gemini
            # Someone is waiting: Lite models first, 20 s per call, give up after 45 s and show the posts.
            llm = Gemini(rpm=30, timeout=20, prefer_lite=True, budget=45)
        except Exception:
            llm = None
        with st.spinner("Finding matching posts and checking the answer (up to 45 seconds)..."):
            result = K.answer(question, df, index, llm)
        st.markdown("".join(f"<span class='uc-check {'ok' if ok else 'no'}'>{'✓' if ok else '✗'} {name}: {note}</span>"
                            for name, ok, note in result["gates"]), unsafe_allow_html=True)
        counts = result["stats"]
        if counts and counts.get("matching_posts"):
            box = st.warning if counts["matching_posts"] < 10 else st.info
            box(f"{counts['matching_posts']} matching posts · {counts['returned']} came back · {counts['lost']} lost "
                f"the repeat · {counts['nothing_wrong']} where nothing went wrong.")
        if result["claims"]:
            by_id = df.set_index("record_id")
            st.markdown("**What the posts say**")
            for c in result["claims"]:
                where = source_name(by_id.loc[c["record_id"], "source"]) if c["record_id"] in by_id.index else ""
                st.markdown(f"- {c['claim']}<div class='uc-post'>“{c['quote']}”<br><small>{where} · {c['record_id']}"
                            f"</small></div>", unsafe_allow_html=True)
        else:
            st.warning("No answer passed every check, so here are the matching posts instead.")
        if counts:
            with st.expander("Counts behind the answer (from code)"):
                st.json(counts)
        if len(result["evidence"]):
            with st.expander(f"Matching posts ({len(result['evidence'])})", expanded=not result["claims"]):
                for row in result["evidence"].head(12).itertuples():
                    link = f" · [open]({row.link})" if getattr(row, "link", "") else ""
                    st.markdown(f"**{row.record_id}** · {source_name(row.source)} · {row.group}{link}  \n"
                                f"{str(row.text)[:400]}")

# ================================================================== browse posts
with t_browse:
    f1, f2, f3 = st.columns(3)
    want_group = f1.multiselect("Outcome", ["Returned", "Lost the repeat", "Unclear"])
    want_reason = f2.multiselect("Reason", list(CODEBOOK["themes"]["values"]))
    want_need = f3.multiselect("Unmet need", list(CODEBOOK["unmet_need"]["values"]))
    words = st.text_input("Contains the words")
    found = df
    if want_group:
        found = found[found["group"].isin(want_group)]
    if want_reason:
        found = found[found["theme_list"].map(lambda t: bool(set(t) & set(want_reason)))]
    if want_need:
        found = found[found["unmet_need"].isin(want_need)]
    if words:
        found = found[found["text"].str.contains(words, case=False, na=False, regex=False)]
    st.caption(f"{len(found)} posts · first 150 shown")
    labels = ["category", "return_status", "went_wrong", "themes", "need_trigger", "planning_mode",
              "expectation_after", "turn_to_next", "outside_app", "unmet_need", "household", "found_via"]
    for row in found.head(150).itertuples():
        with st.expander(f"{source_name(row.source)} · {row.group} · {row.primary_theme} · {row.record_id}"):
            st.write(str(row.text)[:1500])
            st.caption(f"Quote the AI relied on: “{row.evidence_quote}”")
            st.dataframe(pd.DataFrame({"Label": labels, "Value": [str(getattr(row, f, "")) for f in labels]}),
                         hide_index=True, width="stretch")
            if getattr(row, "link", ""):
                st.markdown(f"[See the original post]({row.link})")
    st.download_button("Download these posts (CSV)",
                       found.drop(columns=["theme_list", "outside_list"]).to_csv(index=False),
                       "uc_posts.csv", "text/csv")

# ================================================================== quality checks
with t_quality:
    st.subheader("Golden set results")
    # The engine's labelling prompt on the 20 golden posts (data/golden_rerun.csv), scored by the same code as
    # My Home's golden set (engine/analysis.py). The counts on this dashboard come from the n8n workflow's labels,
    # scored the same way in the caption below.
    cases = (A.golden_cases(golden, golden_rerun)
             if golden is not None and len(golden) and golden_rerun is not None else pd.DataFrame())
    if not cases.empty:
        agree, _ = A.golden_score(golden, golden_rerun)
        result = A.golden_summary(cases)
        g = st.columns(3)
        g[0].metric("Cases passed", f"{result['cases_passed']} of {result['posts']}",
                    help="Relevant or not, and who is speaking, both match my label")
        g[1].metric("Right behaviour", f"{result['right_behaviour']} of {result['posts']}",
                    help="The AI added nothing the post doesn't say")
        g[2].metric("All checks passed", f"{result['all_checks']} of {result['posts']}",
                    help=f"Every answer matches my label · {result['agree']} of {result['answers']} answers agree")
        base = A.golden_summary(A.golden_cases(golden, df_all))
        st.caption(f"Answers by: AI ({golden_rerun['model'].iloc[0]}) with the engine's labelling prompt "
                   "(engine/label.py) · labels: 20 posts picked at random (seed 42), drafted by Claude from the "
                   "codebook, checked and agreed by me · the posts counted on this dashboard carry the n8n workflow's "
                   f"labels, which agree on {base['agree']} of {base['answers']} answers, with {base['all_checks']} of "
                   f"{base['posts']} posts right on every answer")
        st.dataframe(pd.DataFrame({
            "Field": agree["field"].map(A.GOLDEN_NAMES), "Posts compared": agree["n"].astype(int),
            "Agree": (agree["agreement"] * agree["n"] / 100).round().astype(int),
            "Agreement": agree["agreement"].map(lambda v: f"{v:.0f}%"),
            "Cohen's kappa": agree["kappa"].map(lambda v: "–" if pd.isna(v) else f"{v:.2f}")}),
            hide_index=True, width="stretch")
        per_post = A.golden_posts(golden, golden_rerun).assign(
            agree=lambda d: d["agree"].astype(str) + " of " + d["answers"].astype(str))
        if st.toggle("Show only posts where the AI and I differ", value=False):
            per_post = per_post[~per_post["all_checks"]]
        st.dataframe(per_post[["id", "post", "expected", "got", "pass", "agree", "differs"]], hide_index=True,
                     width="stretch", height=738,
                     column_config={"id": st.column_config.TextColumn("id", width=50),
                                    "post": st.column_config.TextColumn("post", width="large"),
                                    "expected": st.column_config.TextColumn("expected", width=170),
                                    "got": st.column_config.TextColumn("got", width=170),
                                    "pass": st.column_config.CheckboxColumn("pass", width=50),
                                    "agree": st.column_config.TextColumn("answers agree", width=110),
                                    "differs": st.column_config.TextColumn("where the AI differs (mine → AI's)",
                                                                           width="large")})
        st.download_button("Download every answer (CSV)", cases.to_csv(index=False), "golden_set_answers.csv",
                           "text/csv")
    else:
        n = len(gset) if gset is not None else 0
        st.caption(f"{n} posts were picked at random across sources and are waiting for labels "
                   "(data/golden_labels.csv). Results appear here once they're in.")

    st.subheader("Checks on every AI label")
    status = df_all["gate_status"].value_counts()
    q = st.columns(4)
    q[0].metric("Passed on the first try", int(status.get("passed_first", 0)))
    q[1].metric("Passed after a retry", int(status.get("passed_retry", 0)))
    q[2].metric("Rejected and left out", int(status.get("rejected", 0)))
    labeller = run_log.get("models", {}).get("labelling", "")
    q[3].metric("Labelling model", labeller.split(" ")[0] if labeller else "–", help=labeller or None)
    st.caption("A label is kept only if it uses an allowed value, its quote appears word for word in the post, and "
               "its labels don't contradict each other. A failed label gets one retry and is then dropped.")
    if run_log.get("corrections"):
        with st.expander(f"My corrections to AI labels ({len(run_log['corrections'])})"):
            st.dataframe(pd.DataFrame(run_log["corrections"]), hide_index=True, width="stretch")
    dropped = df_all[df_all["gate_status"] == "rejected"]
    if len(dropped):
        with st.expander(f"Dropped labels and the reason ({len(dropped)})"):
            st.dataframe(dropped[["record_id", "source", "gate_fails"]].assign(source=lambda d: d["source"].map(source_name)),
                         hide_index=True, width="stretch")
    if os.path.exists("data/seed/freetext_mapping.json"):
        with st.expander("How the n8n run's free-text answers were mapped to the codebook"):
            mapping = json.load(open("data/seed/freetext_mapping.json", encoding="utf-8"))
            which = st.selectbox("Field", list(mapping))
            st.dataframe(pd.DataFrame(list(mapping[which].items()), columns=["n8n answer", "codebook value"]),
                         hide_index=True, width="stretch")
    with st.expander("Run log"):
        st.json(run_log)

# ================================================================== method
with t_method:
    seed = run_log.get("seed", {})
    steps = pd.DataFrame([
        ("Collect", "Code", "Play Store and App Store reviews of the Urban Company app, Reddit threads found through "
                            "Google, Google results (review and complaint sites, Quora, blogs) and YouTube comments. "
                            "India only. Authors kept only as one-way hashes; phone numbers and e-mails masked."),
        ("Filter", "Code", "Remove duplicates, posts under 25 characters or older than 365 days, InstaHelp and other "
                           "countries; keep posts about home and beauty services."),
        ("Label", "Gemini, temperature 0", f"Each post is labelled with a {len(CODEBOOK)}-field codebook built from "
                                           "the brief's questions, plus a word-for-word quote that supports it."),
        ("Check", "Code", "Allowed values only, the quote must be in the post, labels must agree with each other. One "
                          "retry, then the label is dropped."),
        ("Analyse", "Code", "Shares, came back vs lost, segments, the repeat-booking tree and the need score. The AI "
                            "produces no numbers."),
        ("Validate", "Claude + me", "20 posts picked at random across sources; labels drafted by Claude, checked and "
                                   "agreed by me post by post, then compared with the n8n labels and with the "
                                   "engine's own labelling prompt."),
        ("Ask", "Gemini + code", "Questions answered only from matching posts, behind four visible checks."),
    ], columns=["Step", "Done by", "What happens"])
    st.subheader("How the engine works")
    st.dataframe(steps, hide_index=True, width="stretch")
    st.markdown(f"**The metric.** {PROJECT['metric']}")
    st.markdown("**What it can't do.** Public posts lean towards complaints and very happy customers, and people who "
                "quietly stop rarely post. Household, city and how they found Urban Company are seldom stated. A post's "
                "date isn't a booking date, so the engine can't measure the 90-day repeat rate itself: it shows where "
                "to look, and interviews and booking data confirm it. " + seed.get("sample_note", ""))
    st.subheader("Posts at each step, by source")
    flow = (rec.assign(source=rec["source"].map(source_name)).groupby(["source", "status"]).size()
            .unstack(fill_value=0))
    flow.insert(0, "collected", flow.sum(axis=1))
    labelled = df_all.assign(source=df_all["source"].map(source_name)).groupby("source").agg(
        labelled=("record_id", "size"), kept=("passed", "sum"), core=("core", "sum"))
    st.dataframe(flow.join(labelled).fillna(0).astype(int).sort_values("collected", ascending=False), width="stretch")
