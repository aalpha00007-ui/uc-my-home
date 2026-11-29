"""Small Gemini client (REST, no SDK). Fails safely so the app can fall back to rules and templates.

Key: GEMINI_API_KEY in the environment or in Streamlit secrets.
Model: GEMINI_MODEL (optional). Otherwise the client asks Google which Flash models this key can use
(model names change every few months), tries the newest fast ones first, and remembers the one that answered.
"""
from __future__ import annotations

import json
import os
import re
import time

import requests

BASE = "https://generativelanguage.googleapis.com/v1beta"
API = BASE + "/models/{model}:generateContent"
# Tried only if Google's model list can't be read. Aliases first: they follow Google's renames.
FALLBACK_MODELS = ["gemini-flash-lite-latest", "gemini-flash-latest"]
SKIP = re.compile(r"image|live|audio|tts|embed|vision|thinking|exp|learnlm|robotics|computer|native", re.I)
# Thinking settings to try, newest style first: 3.x models take a level, 2.5 models take a budget.
THINKING = [{"thinkingLevel": "minimal"}, {"thinkingLevel": "low"}, {"thinkingBudget": 0}, None]
UNKNOWN = "unknown"   # thinking setting not yet learned for a model


def rank_models(entries: list[dict]) -> list[str]:
    """Order Google's model list for a short routing call: Flash only, stable before preview, newest first,
    Lite before full Flash. Returns bare model ids (no 'models/' prefix)."""
    picked = []
    for m in entries:
        name = str(m.get("name", "")).removeprefix("models/")
        methods = m.get("supportedGenerationMethods") or m.get("supportedActions") or []
        if "flash" not in name or "generateContent" not in methods or SKIP.search(name):
            continue
        v = re.search(r"gemini-(\d+(?:\.\d+)?)", name)
        version = float(v.group(1)) if v else 0.0
        picked.append(("preview" in name, -version, "lite" not in name, len(name), name))
    return [p[-1] for p in sorted(picked)]


class LLMError(Exception):
    pass


def _secret(name: str) -> str:
    if os.environ.get(name):
        return os.environ[name].strip()
    try:
        import streamlit as st
        return str(st.secrets.get(name, "") or "").strip()
    except Exception:  # noqa: BLE001
        return ""


class Gemini:
    def __init__(self, key: str | None = None, timeout: int = 12):
        self.key = key if key is not None else _secret("GEMINI_API_KEY")
        self.pinned = _secret("GEMINI_MODEL")
        self._models: list[str] | None = None   # filled on first use
        self.working = None                     # (model, thinking setting) that last answered
        self.timeout = timeout
        self.last_model = None
        self.last_seconds = 0.0
        self.last_error = None

    @property
    def available(self) -> bool:
        return bool(self.key)

    @property
    def models(self) -> list[str]:
        if self._models is None:
            found = []
            if self.key:
                try:
                    r = requests.get(BASE + "/models", params={"key": self.key, "pageSize": 200}, timeout=8)
                    if r.status_code == 200:
                        found = rank_models(r.json().get("models", []))
                except (requests.RequestException, ValueError):
                    pass
            order = ([self.pinned] if self.pinned else []) + found[:4] + FALLBACK_MODELS
            self._models = list(dict.fromkeys(order))   # keep order, drop repeats
        return self._models

    def _call(self, system: str, user: str, as_json: bool) -> str:
        if not self.available:
            raise LLMError("No GEMINI_API_KEY configured.")
        base = {"temperature": 0.1, "maxOutputTokens": 2048}
        if as_json:
            base["responseMimeType"] = "application/json"
        if self.working:   # the model and setting that answered last time go first
            tries = [self.working] + [(m, UNKNOWN) for m in self.models if m != self.working[0]]
        else:
            tries = [(m, UNKNOWN) for m in self.models]
        errors = []
        started = time.monotonic()
        for model, known in tries:
            if time.monotonic() - started > 2 * self.timeout:   # don't keep the customer waiting
                errors.append("gave up after %ds" % int(time.monotonic() - started))
                break
            settings = THINKING if known == UNKNOWN else [known]
            t0 = time.monotonic()
            r = None
            for thinking in settings:
                gen = dict(base)
                if thinking:
                    gen["thinkingConfig"] = dict(thinking)
                try:
                    r = requests.post(API.format(model=model), params={"key": self.key}, timeout=self.timeout,
                                      json=self._body(system, user, gen))
                except requests.RequestException as e:
                    errors.append(f"{model}: {e.__class__.__name__}")
                    r = None
                    break
                # A model that doesn't take this thinking setting says so with a 400; try the next style.
                if r.status_code == 400 and "think" in r.text.lower() and thinking is not settings[-1]:
                    continue
                break
            if r is None:
                continue
            self.last_seconds = time.monotonic() - t0
            if r.status_code in (404, 429, 500, 502, 503, 504):
                errors.append(f"{model}: HTTP {r.status_code}")
                continue
            if r.status_code != 200:
                detail = r.text[:200]
                if r.status_code in (400, 403) and "API key" in r.text:
                    detail = "the API key was rejected"
                self.last_error = f"{model}: HTTP {r.status_code} ({detail})"
                raise LLMError(self.last_error)
            try:
                parts = r.json()["candidates"][0]["content"]["parts"]
                text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
            except (KeyError, IndexError, ValueError):
                errors.append(f"{model}: empty reply")
                continue
            if text:
                self.last_model = model
                self.last_error = None
                self.working = (model, thinking)
                return text
            errors.append(f"{model}: empty reply")
        self.last_error = "; ".join(errors) or "No model answered."
        raise LLMError(self.last_error)

    @staticmethod
    def _body(system: str, user: str, gen: dict) -> dict:
        return {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": gen}

    def json(self, system: str, user: str) -> dict:
        text = self._call(system, user, as_json=True)
        text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        try:
            out = json.loads(text)
        except ValueError as e:
            raise LLMError(f"Not valid JSON: {text[:120]}") from e
        if not isinstance(out, dict):
            raise LLMError("JSON was not an object.")
        return out

    def text(self, system: str, user: str) -> str:
        return self._call(system, user, as_json=False)
