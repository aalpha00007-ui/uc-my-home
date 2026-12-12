"""AI coding: label every candidate post against the codebook, then gate it.

- temperature 0, JSON schema output, posts sent in small batches
- every output goes through engine/gates.py
- a failing output gets ONE retry (alone, with the failure reasons)
- still failing -> rejected, logged in data/gate_log.csv, excluded from analysis
- progress is cached in data/cache/labels.jsonl so a stopped run resumes
"""
import json
import os
from datetime import datetime, timezone

import pandas as pd

from .config import CODEBOOK, PROJECT, NS
from .gates import check
from .llm import Gemini

CACHE = "data/cache/labels.jsonl"
RETRY_AT_END = True   # failed posts can be retried together at the end (lets the app spot an old copy of this module)


def _schema():
    props = {"record_id": {"type": "STRING"}}
    for f, spec in CODEBOOK.items():
        if spec.get("multi"):
            props[f] = {"type": "ARRAY", "items": {"type": "STRING", "enum": spec["values"]}}
        else:
            props[f] = {"type": "STRING", "enum": spec["values"]}
    props["city"] = {"type": "STRING"}
    props["evidence_quote"] = {"type": "STRING"}
    props["summary"] = {"type": "STRING"}
    return {"type": "OBJECT", "properties": {"items": {"type": "ARRAY", "items": {
        "type": "OBJECT", "properties": props, "required": list(props)}}}, "required": ["items"]}


def _system():
    lines = [
        f"You are a careful qualitative researcher coding public feedback for {PROJECT['team']}.",
        f"Research goal: {PROJECT['goal']}.",
        f"Metric: {PROJECT['metric']}",
        "",
        "Code each post against this codebook. Use ONLY the listed values.",
    ]
    for f, spec in CODEBOOK.items():
        many = " (one or more)" if spec.get("multi") else ""
        lines.append(f"- {f}{many}: {spec['q']} Values: {' | '.join(spec['values'])}")
    lines += [
        "- city: the Indian city named in the post, else 'Not stated'.",
        "- evidence_quote: copy 6-30 words EXACTLY as written in the post (same spelling, "
        "Hinglish kept) that best supports your labels. Never paraphrase.",
        "- summary: one plain sentence, max 20 words, saying what happened.",
        "",
        "Rules:",
        f"- Use '{NS}' (or 'None stated') unless the post says it. Do not guess age, income, household or city.",
        "- If relevant is 'No', set every other coded field to its 'Not stated'/'Other'/'None stated' value.",
        "- 'Booked again' only when the post says they booked again; 'Will book again' for stated intent.",
        "- went_wrong='No' cannot go with 'Poor job / redo / refund' or 'Cancelled or no-show'.",
        "- return_timing only when return_status is 'Booked again'.",
        "- You do not give advice; you only label.",
        "",
        "More rules (see AI_EVIDENCE_LOG.md):",
        "- relevant: 'No' for people asking for work at Urban Company, professionals advertising their own services, "
        "people building or researching another app, articles, ads and company documents.",
        "- themes: list every reason that fits. If the customer is satisfied and nothing went wrong, include "
        "'Happy, no reason to switch'. If they complain about a price, fee, charge, parts cost or a non-refundable "
        "amount, include 'Price or add-on charges felt unfair'. Use 'Other' only when no listed reason fits.",
        "- category: the service the post names (AC, cleaning, salon, pest control, an installation by an electrician, "
        "plumber or carpenter, a product from Urban Company's Native range). If the post names no service, use "
        "'Not stated'; never guess it from the kind of complaint.",
        "- return_status: 'Booked again' when the post says or plainly shows repeat use (for example 'every time', "
        "'I always book', 'I have never had a cancellation'); 'Won't book again' when they say it isn't worth it or "
        "they won't use it; 'Stopped using' only when they say they stopped. Otherwise 'Not stated'.",
        "- turn_to_next: 'Urban Company again' when they say they keep using or recommend Urban Company for their "
        "next jobs; otherwise only what the post says.",
        "- went_wrong: 'Yes' only when the post describes a booking, product, charge or support contact that went "
        "wrong; a general suggestion without a specific incident is 'Not stated'.",
        "- unmet_need: when something went wrong, name the need the problem points to (a poor, late or incomplete "
        "job: 'Job done right first time, easy redo or warranty'; support that doesn't respond: 'Support that "
        "resolves problems fast and fairly'; charges: 'Upfront, fair price (parts, add-ons, visit fee)'). "
        "Use 'None stated' only when nothing went wrong and no need is named.",
    ]
    return "\n".join(lines)


def _prompt(batch: pd.DataFrame, feedback: dict | None = None):
    parts = ["Code these posts. Return one item per record_id.\n"]
    for _, r in batch.iterrows():
        meta = f"source={r['source']}; rating={r.get('rating', '')}; context={str(r.get('title', ''))[:120]}"
        parts.append(f"<post record_id=\"{r['record_id']}\" {meta}>\n{r['text']}\n</post>")
        if feedback and r["record_id"] in feedback:
            parts.append(f"Your previous output for {r['record_id']} failed these checks; fix them: "
                         + "; ".join(feedback[r["record_id"]]))
    return "\n".join(parts)


def _flatten(label: dict) -> dict:
    out = dict(label)
    for f, spec in CODEBOOK.items():
        if spec.get("multi"):
            v = out.get(f) or []
            out[f] = " | ".join(v) if isinstance(v, list) else str(v)
    return out


def _load_cache(path: str = CACHE):
    done = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    row = json.loads(line)
                    done[row["record_id"]] = row
                except json.JSONDecodeError:
                    pass
    return done


NOT_APPLICABLE = {"themes": "Other", "outside_app": "None stated"}


def fill_not_relevant(label: dict) -> dict:
    """The codebook gives a post marked not relevant 'Other' as its theme and 'None stated' for what was done outside
    the app. The model sometimes leaves those two lists empty instead; code fills them in before the checks."""
    if label and label.get("relevant") == "No":
        for field, value in NOT_APPLICABLE.items():
            if not label.get(field):
                label[field] = [value]
    return label


def label_records(cands: pd.DataFrame, run_id: str, batch_size: int = 8, rpm: int = 10,
                  limit: int | None = None, log=print, cache: str | None = CACHE,
                  retry_at_end: bool = False) -> pd.DataFrame:
    """cache=None labels in memory only (used for one-off re-runs such as the golden set).
    retry_at_end=True keeps posts that fail a check as "pending" and retries them all together after the last batch,
    in calls of batch_size, so a run with big batches needs few extra calls (for a daily call limit)."""
    if cache:
        os.makedirs(os.path.dirname(cache), exist_ok=True)
    llm = Gemini(rpm=rpm)
    done = _load_cache(cache) if cache else {}
    todo = cands[~cands["record_id"].isin(done)]
    if limit:
        todo = todo.head(max(0, limit - len(done)))
    log(f"AI coding with {llm.model}: {len(done)} cached, {len(todo)} to code")
    system, schema = _system(), _schema()
    text_by_id = dict(zip(cands["record_id"], cands["text"]))

    def _save(row):
        if cache:
            with open(cache, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        done[row["record_id"]] = row

    for start in range(0, len(todo), batch_size):
        batch = todo.iloc[start:start + batch_size]
        try:
            items = llm.json(system, _prompt(batch), schema).get("items", [])
        except Exception as e:
            log(f"  batch {start // batch_size + 1} failed: {e}")
            continue
        by_id = {str(i.get("record_id")): i for i in items}
        retry = {}
        for rid in batch["record_id"]:
            lab = by_id.get(rid)
            fails = ["missing from model output"] if lab is None else check(fill_not_relevant(lab), text_by_id[rid])
            if not fails:
                _save({**_flatten(lab), "record_id": rid, "gate_status": "passed_first",
                       "gate_fails": "", "model": llm.model, "run_id": run_id})
            else:
                retry[rid] = fails
        if retry_at_end:                                 # keep them for one retry after the last batch
            for rid, fails in retry.items():
                lab = by_id.get(rid)
                _save({**(_flatten(lab) if lab else {}), "record_id": rid, "gate_status": "pending",
                       "first_fails": "; ".join(fails), "model": llm.model, "run_id": run_id})
            retry = {}
        # one retry for the failing posts of this batch, together in one call, each with its reasons
        again = {}
        if retry:
            try:
                items = llm.json(system, _prompt(batch[batch["record_id"].isin(retry)], retry), schema).get("items", [])
                again = {str(i.get("record_id")): i for i in items}
            except Exception as e:   # the call itself failed (busy or out of quota): leave these posts for a later pass
                log(f"  batch {start // batch_size + 1} retry failed: {e}")
                retry = {}
        for rid, fails in retry.items():
            lab = again.get(rid)
            new_fails = ["missing from model output"] if lab is None else check(fill_not_relevant(lab), text_by_id[rid])
            if not new_fails:
                _save({**_flatten(lab), "record_id": rid, "gate_status": "passed_retry",
                       "gate_fails": "; ".join(fails), "model": llm.model, "run_id": run_id})
            else:
                base = _flatten(lab) if lab else {}
                _save({**base, "record_id": rid, "gate_status": "rejected",
                       "gate_fails": "; ".join(new_fails), "first_fails": "; ".join(fails),
                       "model": llm.model, "run_id": run_id})
        n = min(start + batch_size, len(todo))
        if batch_size >= 20 or n % (batch_size * 10) == 0 or n == len(todo):   # big batches: report each one
            log(f"  coded {n}/{len(todo)}")

    if retry_at_end:
        waiting = [r for r in cands["record_id"] if r in done and done[r].get("gate_status") == "pending"]
        for start in range(0, len(waiting), batch_size):
            chunk = waiting[start:start + batch_size]
            first = {rid: str(done[rid].get("first_fails", "")).split("; ") for rid in chunk}
            try:
                items = llm.json(system, _prompt(cands[cands["record_id"].isin(chunk)], first), schema).get("items", [])
            except Exception as e:                       # busy or out of quota: they stay pending for a later pass
                log(f"  retry of {len(chunk)} posts failed: {e}")
                continue
            again = {str(i.get("record_id")): i for i in items}
            for rid in chunk:
                lab = again.get(rid)
                new_fails = ["missing from model output"] if lab is None else check(fill_not_relevant(lab), text_by_id[rid])
                if not new_fails:
                    _save({**_flatten(lab), "record_id": rid, "gate_status": "passed_retry",
                           "gate_fails": "; ".join(first[rid]), "model": llm.model, "run_id": run_id})
                else:
                    base = _flatten(lab) if lab else {}
                    _save({**base, "record_id": rid, "gate_status": "rejected", "gate_fails": "; ".join(new_fails),
                           "first_fails": "; ".join(first[rid]), "model": llm.model, "run_id": run_id})
            log(f"  retried {len(chunk)} posts that failed a check")

    rows = [done[r] for r in cands["record_id"] if r in done and done[r].get("gate_status") != "pending"]
    return pd.DataFrame(rows)


def stamp():
    return datetime.now(timezone.utc).strftime("run_%Y-%m-%dT%H-%M")
