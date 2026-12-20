"""Groq API client with timeout, retries/backoff, rate-limit handling, and JSON validation."""
from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

import httpx

from backend.config import GROQ_API_KEY, GROQ_MODEL, GROQ_TIMEOUT_SECONDS

logger = logging.getLogger("flowsense.groq")

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"

_LAST_STATUS: dict[str, Any] = {
    "configured": bool(GROQ_API_KEY),
    "model": GROQ_MODEL,
    "state": "ready" if GROQ_API_KEY else "unconfigured",
    "last_error": None,
}


def get_groq_status() -> dict[str, Any]:
    return {
        "configured": bool(GROQ_API_KEY),
        "model": GROQ_MODEL if GROQ_API_KEY else None,
        "state": _LAST_STATUS["state"] if GROQ_API_KEY else "unconfigured",
        "last_error": _LAST_STATUS["last_error"],
    }


def _strip_json(content: str) -> dict[str, Any]:
    raw = (content or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1 and end > start:
        return json.loads(raw[start : end + 1])
    return json.loads(raw)


def groq_chat(
    messages: list[dict[str, str]],
    *,
    json_mode: bool = False,
    temperature: float = 0.1,
    max_retries: int = 2,
    timeout_seconds: float | None = None,
    api_key_override: str | None = None,
) -> tuple[str | None, str | None]:
    """Call Groq Chat Completions API reliably. Returns (text, error_message)."""
    key = api_key_override if api_key_override is not None else GROQ_API_KEY
    if not key:
        _LAST_STATUS.update({"state": "unconfigured", "last_error": "GROQ_API_KEY not configured"})
        return None, "GROQ_API_KEY not configured"

    payload: dict[str, Any] = {
        "model": GROQ_MODEL,
        "messages": messages,
        "temperature": temperature,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    timeout = timeout_seconds or GROQ_TIMEOUT_SECONDS
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}

    last_err: str | None = None
    for attempt in range(max_retries + 1):
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(GROQ_CHAT_URL, headers=headers, json=payload)

            if resp.status_code == 200:
                data = resp.json()
                text = data["choices"][0]["message"]["content"]
                _LAST_STATUS.update({"state": "online", "last_error": None})
                return text, None

            if resp.status_code == 429:
                last_err = "Groq rate limit exceeded (HTTP 429)"
                logger.warning("%s (attempt %d/%d)", last_err, attempt + 1, max_retries + 1)
                if attempt < max_retries:
                    time.sleep(0.8 * (2**attempt))
                    continue
            elif resp.status_code in (500, 502, 503, 504):
                last_err = f"Groq transient error (HTTP {resp.status_code})"
                logger.warning("%s (attempt %d/%d)", last_err, attempt + 1, max_retries + 1)
                if attempt < max_retries:
                    time.sleep(0.5 * (2**attempt))
                    continue
            else:
                last_err = f"Groq API error (HTTP {resp.status_code})"
                logger.error("%s", last_err)
                break
        except httpx.TimeoutException:
            last_err = "Groq API request timed out"
            logger.warning("%s (attempt %d/%d)", last_err, attempt + 1, max_retries + 1)
            if attempt < max_retries:
                time.sleep(0.5 * (2**attempt))
        except Exception as exc:
            last_err = f"Groq connection error: {type(exc).__name__}"
            logger.warning("%s", last_err)
            break

    _LAST_STATUS.update({"state": "fallback", "last_error": last_err})
    return None, last_err


def groq_extract_json(
    system_prompt: str,
    user_prompt: str,
    *,
    api_key_override: str | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    text, err = groq_chat(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        json_mode=True,
        temperature=0.0,
        api_key_override=api_key_override,
    )
    if err or not text:
        return None, err
    try:
        parsed = _strip_json(text)
        if not isinstance(parsed, dict):
            return None, "Groq JSON response was not an object"
        return parsed, None
    except Exception:
        return None, "Groq returned invalid JSON"
