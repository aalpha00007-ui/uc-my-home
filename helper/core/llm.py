"""Small Gemini client (REST, no SDK). Fails safely so the app can fall back to rules and templates.

Key: GEMINI_API_KEY in the environment or in Streamlit secrets.
Model: GEMINI_MODEL (optional). Defaults to the 'latest Flash' alias, then gemini-2.5-flash.
"""
from __future__ import annotations

import json
import os
import time

import requests

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODELS = ["gemini-flash-latest", "gemini-2.5-flash"]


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
    def __init__(self, key: str | None = None, timeout: int = 15):
        self.key = key if key is not None else _secret("GEMINI_API_KEY")
        pinned = _secret("GEMINI_MODEL")
        self.models = ([pinned] if pinned else []) + [m for m in DEFAULT_MODELS if m != pinned]
        self.timeout = timeout
        self.last_model = None
        self.last_seconds = 0.0
        self.last_error = None

    @property
    def available(self) -> bool:
        return bool(self.key)

    def _call(self, system: str, user: str, as_json: bool) -> str:
        if not self.available:
            raise LLMError("No GEMINI_API_KEY configured.")
        # Thinking models spend output tokens on hidden reasoning; a short routing answer needs none,
        # so ask for no thinking and leave room for the reply.
        cfg = {"temperature": 0.1, "maxOutputTokens": 2048, "thinkingConfig": {"thinkingBudget": 0}}
        if as_json:
            cfg["responseMimeType"] = "application/json"
        errors = []
        for model in self.models:
            t0 = time.monotonic()
            gen = dict(cfg)
            try:
                r = requests.post(API.format(model=model), params={"key": self.key}, timeout=self.timeout,
                                  json=self._body(system, user, gen))
                if r.status_code == 400 and "thinking" in r.text.lower():   # model without a thinking setting
                    gen.pop("thinkingConfig", None)
                    r = requests.post(API.format(model=model), params={"key": self.key}, timeout=self.timeout,
                                      json=self._body(system, user, gen))
            except requests.RequestException as e:
                errors.append(f"{model}: {e.__class__.__name__}")
                continue
            self.last_seconds = time.monotonic() - t0
            if r.status_code in (404, 429, 500, 502, 503):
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
                text = "".join(p.get("text", "") for p in parts).strip()
            except (KeyError, IndexError, ValueError):
                errors.append(f"{model}: empty reply")
                continue
            if text:
                self.last_model = model
                self.last_error = None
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
