"""Small Gemini client (REST, no SDK) with JSON output and polite rate limiting.

Set GEMINI_API_KEY in .env (laptop) or in Streamlit secrets (hosted app).
GEMINI_MODEL pins a model. Otherwise the client asks Google which Flash models the key can use (names change
every few months), tries the newest stable full Flash first, and remembers the one and the thinking setting
that worked.
"""
import json
import os
import re
import time

import requests

BASE = "https://generativelanguage.googleapis.com/v1beta"
API = BASE + "/models/{model}:generateContent"
FALLBACK_MODELS = ["gemini-flash-latest", "gemini-flash-lite-latest"]   # aliases follow Google's renames
SKIP = re.compile(r"image|live|audio|tts|embed|vision|thinking|exp|learnlm|robotics|computer|native", re.I)
# 3.x models take a thinking level, 2.5 models a budget; a model that refuses one says so with a 400.
THINKING = [{"thinkingLevel": "low"}, {"thinkingBudget": 1024}, None]
UNKNOWN = "unknown"


def rank_models(entries: list) -> list:
    """Flash models that can generate text: stable before preview, newest first, full Flash before Lite."""
    picked = []
    for m in entries:
        name = str(m.get("name", "")).removeprefix("models/")
        methods = m.get("supportedGenerationMethods") or m.get("supportedActions") or []
        if "flash" not in name or "generateContent" not in methods or SKIP.search(name):
            continue
        v = re.search(r"gemini-(\d+(?:\.\d+)?)", name)
        picked.append(("preview" in name, -(float(v.group(1)) if v else 0.0), "lite" in name, len(name), name))
    return [p[-1] for p in sorted(picked)]


def get_key():
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        try:  # hosted on Streamlit Cloud
            import streamlit as st
            key = str(st.secrets.get("GEMINI_API_KEY", "")).strip()
        except Exception:
            key = ""
    return key


def model_name():
    m = os.getenv("GEMINI_MODEL", "").strip()
    if not m:
        try:
            import streamlit as st
            m = str(st.secrets.get("GEMINI_MODEL", "")).strip()
        except Exception:
            m = ""
    return m


class Gemini:
    def __init__(self, rpm: int = 10, timeout: int = 60, prefer_lite: bool = False,
                 budget: float | None = None):
        """prefer_lite and budget are for someone waiting on screen (the app's Ask tab):
        try Lite models first, and give up after `budget` seconds so the app can show the evidence instead."""
        self.key = get_key()
        if not self.key:
            raise RuntimeError("GEMINI_API_KEY is not set. Add it to .env (see .env.example).")
        self.pinned = model_name()
        self.timeout = timeout
        self.prefer_lite = prefer_lite
        self.budget = budget
        self.min_gap = 60.0 / max(rpm, 1)
        self._last = 0.0
        self._models = None
        self.working = None          # (model, thinking setting) that last answered

    @property
    def model(self) -> str:
        """The model that answered last, or the one that will be tried first."""
        return self.working[0] if self.working else (self.models[0] if self.models else "")

    @property
    def models(self) -> list:
        if self._models is None:
            found = []
            try:
                r = requests.get(BASE + "/models", params={"key": self.key, "pageSize": 200}, timeout=10)
                if r.status_code == 200:
                    found = rank_models(r.json().get("models", []))
            except (requests.RequestException, ValueError):
                pass
            order = ([self.pinned] if self.pinned else []) + found[:4] + FALLBACK_MODELS
            if self.prefer_lite:     # stable sort: Lite first, otherwise the same order
                order = sorted(order, key=lambda name: "lite" not in name)
            self._models = list(dict.fromkeys(order))
        return self._models

    def _wait(self):
        gap = time.time() - self._last
        if gap < self.min_gap:
            time.sleep(self.min_gap - gap)
        self._last = time.time()

    def json(self, system: str, prompt: str, schema: dict | None = None,
             temperature: float = 0.0, max_tries: int = 5) -> dict:
        gen = {"temperature": temperature, "responseMimeType": "application/json"}
        if schema:
            gen["responseSchema"] = schema
        tries = ([self.working] if self.working else []) + \
                [(m, UNKNOWN) for m in self.models if not self.working or m != self.working[0]]
        last_err = None
        attempt = 0
        started = time.monotonic()

        def left():
            return None if self.budget is None else self.budget - (time.monotonic() - started)

        while tries and attempt < max_tries:
            if left() is not None and left() < 2:           # someone is waiting: stop, show the evidence
                last_err = f"{last_err or 'no answer'}; gave up after {self.budget:.0f} s"
                break
            model, known = tries[0]
            attempt += 1
            settings = THINKING if known == UNKNOWN else [known]
            r, used = None, None
            for thinking in settings:
                body_gen = dict(gen)
                if thinking:
                    body_gen["thinkingConfig"] = dict(thinking)
                body = {"systemInstruction": {"parts": [{"text": system}]},
                        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                        "generationConfig": body_gen}
                self._wait()
                try:
                    wait_for = self.timeout if left() is None else max(2.0, min(self.timeout, left()))
                    r = requests.post(API.format(model=model), params={"key": self.key}, json=body,
                                      timeout=wait_for)
                except requests.RequestException as e:
                    last_err, r = f"{model}: {e.__class__.__name__}", None
                    break
                used = thinking
                if r.status_code == 400 and "think" in r.text.lower() and thinking is not settings[-1]:
                    continue
                break
            if r is None:                                   # network error or timeout: next model
                tries.pop(0)
                continue
            if r.status_code == 404:                        # model renamed or retired
                last_err = f"{model}: HTTP 404"
                tries.pop(0)
                continue
            if r.status_code in (429, 500, 502, 503, 504):
                last_err = f"{model}: HTTP {r.status_code}"
                if left() is not None and len(tries) > 1:   # someone is waiting: switch model at once
                    time.sleep(1)
                else:
                    pause = min(30, 5 * attempt)
                    time.sleep(pause if left() is None else max(0.0, min(pause, left() - 2)))
                if len(tries) > 1:                          # a busy model: try the next one
                    tries.append(tries.pop(0))
                continue
            if r.status_code != 200:
                if r.status_code in (400, 403) and "API key" in r.text:
                    raise RuntimeError("Gemini rejected the API key")
                raise RuntimeError(f"Gemini error {r.status_code}: {r.text[:300]}")
            try:
                parts = r.json()["candidates"][0]["content"]["parts"]
                text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
                text = text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
                out = json.loads(text)
            except (KeyError, IndexError, ValueError) as e:
                last_err = f"{model}: {e.__class__.__name__}"
                continue
            self.working = (model, used)
            return out
        raise RuntimeError(f"Gemini failed after {attempt} tries: {last_err}")
