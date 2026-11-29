"""Gemini client: model choice and thinking settings, with Google's API faked (no key or network needed)."""
import requests

from core import llm
from core.llm import Gemini, rank_models


class Resp:
    def __init__(self, status, body=None, text=""):
        self.status_code, self._body, self.text = status, body, text or str(body)

    def json(self):
        return self._body


def reply(text):
    return Resp(200, {"candidates": [{"content": {"parts": [{"text": text}]}}]})


LISTING = {"models": [
    {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]},
    {"name": "models/gemini-3.5-flash", "supportedGenerationMethods": ["generateContent"]},
    {"name": "models/gemini-3.1-flash-lite", "supportedGenerationMethods": ["generateContent"]},
    {"name": "models/gemini-3.8-flash-preview", "supportedGenerationMethods": ["generateContent"]},
    {"name": "models/gemini-3.5-flash-image", "supportedGenerationMethods": ["generateContent"]},
    {"name": "models/gemini-3.5-pro", "supportedGenerationMethods": ["generateContent"]},
    {"name": "models/text-embedding-004", "supportedGenerationMethods": ["embedContent"]},
]}


def test_rank_prefers_stable_newest_flash_and_skips_others():
    order = rank_models(LISTING["models"])
    assert order[:2] == ["gemini-3.5-flash", "gemini-3.1-flash-lite"]
    assert order[-1] == "gemini-3.8-flash-preview"
    assert not any("image" in m or "pro" in m or "embed" in m for m in order)


def test_uses_a_listed_model_and_learns_the_thinking_setting(monkeypatch):
    posts = []
    monkeypatch.setattr(llm.requests, "get", lambda *a, **k: Resp(200, LISTING))

    def post(url, params, timeout, json):
        posts.append((url.split("/models/")[1].split(":")[0], json["generationConfig"].get("thinkingConfig")))
        return reply('{"tool": "triage"}')

    monkeypatch.setattr(llm.requests, "post", post)
    g = Gemini(key="test")
    assert g.json("sys", "geyser") == {"tool": "triage"}
    assert g.last_model == "gemini-3.5-flash" and g.last_error is None
    assert posts == [("gemini-3.5-flash", {"thinkingLevel": "minimal"})]


def test_falls_back_to_budget_style_for_older_models(monkeypatch):
    monkeypatch.setattr(llm.requests, "get", lambda *a, **k: Resp(200, {"models": [LISTING["models"][0]]}))
    seen = []

    def post(url, params, timeout, json):
        think = json["generationConfig"].get("thinkingConfig")
        seen.append(think)
        if think and "thinkingLevel" in think:
            return Resp(400, text="thinking_level is not supported by this model")
        return reply("ok")

    monkeypatch.setattr(llm.requests, "post", post)
    g = Gemini(key="test")
    assert g.text("s", "u") == "ok"
    assert seen[-1] == {"thinkingBudget": 0}
    seen.clear()
    g.text("s", "u")                       # second call goes straight to what worked
    assert seen == [{"thinkingBudget": 0}]


def test_timeout_then_missing_model_reports_both_and_moves_on(monkeypatch):
    monkeypatch.setattr(llm.requests, "get", lambda *a, **k: Resp(500, {}))   # list unreadable: use aliases

    def post(url, params, timeout, json):
        if "flash-lite-latest" in url:
            raise requests.ReadTimeout()
        return reply("fine")

    monkeypatch.setattr(llm.requests, "post", post)
    g = Gemini(key="test")
    assert g.text("s", "u") == "fine" and g.last_model == "gemini-flash-latest"


def test_rejected_key_is_said_plainly(monkeypatch):
    monkeypatch.setattr(llm.requests, "get", lambda *a, **k: Resp(400, {}))
    monkeypatch.setattr(llm.requests, "post",
                        lambda *a, **k: Resp(400, text="API key not valid. Please pass a valid API key."))
    g = Gemini(key="bad")
    try:
        g.text("s", "u")
    except llm.LLMError:
        pass
    assert "the API key was rejected" in g.last_error


def test_hidden_thought_parts_are_not_the_answer(monkeypatch):
    monkeypatch.setattr(llm.requests, "get", lambda *a, **k: Resp(200, LISTING))
    monkeypatch.setattr(llm.requests, "post", lambda *a, **k: Resp(
        200, {"candidates": [{"content": {"parts": [{"text": "hmm", "thought": True}, {"text": "{}"}]}}]}))
    assert Gemini(key="t").text("s", "u") == "{}"


class FakeGemini:
    """Stands in for the Gemini client in the eval: answers from keywords, fails on one question."""
    available, last_model, last_error = True, "fake-flash", None

    def json(self, system, text):
        t = text.lower()
        if "trips" in t:
            raise llm.LLMError("fake-flash: ReadTimeout")
        if "offer" in t or "do you" in t or "does uc" in t or "urban company" in t:
            return {"tool": "coverage", "confidence": 0.9, "reason": "asks about the catalogue"}
        if "how often" in t or "when should" in t or "due" in t:
            return {"tool": "due", "confidence": 0.9, "reason": "timing"}
        if "technician" in t or "needed" in t or "include" in t:
            return {"tool": "checklist", "confidence": 0.9, "reason": "job quality"}
        return {"tool": "triage", "confidence": 0.9, "reason": "something is broken"}


def test_eval_with_gemini_counts_who_decided(monkeypatch):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))
    import run_eval

    seen = []
    rep = run_eval.gemini_report(FakeGemini(), pause=0, on_progress=lambda i, n: seen.append((i, n)))
    g, base = rep["held_out_gemini"], rep["held_out_trained_model"]
    assert seen[-1] == (20, 20)
    assert g["messages"] == base["messages"] == 20
    assert g["decided_by_rules"] + g["decided_by_gemini"] + g["fell_back_to_trained_model"] == 20
    assert g["fell_back_to_trained_model"] >= 1 and g["gemini_models"] == {"fake-flash": g["decided_by_gemini"]}
    assert g["safety_caught"] == g["safety_cases"]          # rules still run first
    assert "decided_by_gemini" not in base                  # baseline stays the plain trained-model score
