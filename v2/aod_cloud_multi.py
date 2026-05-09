# v2/aod_cloud_multi.py
"""
AOD — Cloud model interface via Groq API.

Changes from original:
- ask_cloud() now accepts optional `history` parameter (list of dicts)
- History is passed directly as messages[] to the Groq chat completions API
- Backward compatible — calling ask_cloud(prompt) still works identically
- Added basic cost estimator (_estimate_cost) used by aod.py task manager
"""

import os
import requests
from typing import List, Optional

_GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
_SYSTEM_MESSAGE = {
    "role": "system",
    "content": (
        "You are AOD, an advanced hybrid AI assistant built by Indian students. "
        "Be concise, helpful, and accurate."
    )
}

# Approximate cost per 1k tokens (Groq free tier is free, but useful for paid fallback)
_COST_PER_1K = {
    "llama-3.1-8b-instant": 0.0001,
    "llama-3.1-70b-versatile": 0.0009,
    "mixtral-8x7b-32768": 0.0006,
    "gemma-7b-it": 0.0001,
}


def _build_messages(prompt: str, history: Optional[List[dict]] = None) -> List[dict]:
    """
    Build the messages array for the Groq chat completions API.

    Structure:
        [system_message, ...history..., current_user_message]

    History messages that already contain a system role are skipped
    (we insert our own system message).
    """
    messages = [_SYSTEM_MESSAGE]

    if history:
        for msg in history:
            if msg.get("role") == "system":
                continue  # skip — we have our own system message
            if msg.get("role") in ("user", "assistant") and msg.get("content"):
                messages.append({"role": msg["role"], "content": msg["content"]})

    messages.append({"role": "user", "content": prompt})
    return messages


def ask_cloud(
    prompt: str,
    history: Optional[List[dict]] = None,
    model: Optional[str] = None,
) -> str:
    """
    Send a prompt to Groq cloud API and return the response.

    Args:
        prompt:  Current user message.
        history: Optional list of previous messages in OpenAI format.
                 If provided, full conversation context is sent to the API.
        model:   Override the Groq model. Defaults to env CLOUD_MODEL or llama-3.1-8b-instant.

    Returns:
        Response string, or "[CLOUD ERROR] ..." on failure.
    """
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if not groq_key:
        return "[CLOUD ERROR] Missing GROQ_API_KEY. Set it in your .env file."

    _model = model or os.getenv("CLOUD_MODEL", "llama-3.1-8b-instant")

    headers = {
        "Authorization": f"Bearer {groq_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": _model,
        "messages": _build_messages(prompt, history=history),
        "temperature": 0.7,
        "max_tokens": 1024,
    }

    try:
        res = requests.post(_GROQ_URL, headers=headers, json=payload, timeout=60)
        res.raise_for_status()
        data = res.json()
        content = (
            data.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
            .strip()
        )
        return content or "[CLOUD ERROR] Empty response from Groq"
    except requests.exceptions.Timeout:
        return "[CLOUD ERROR] Request timed out (60s)"
    except requests.exceptions.HTTPError as e:
        status = e.response.status_code if e.response else "?"
        if status == 401:
            return "[CLOUD ERROR] Invalid GROQ_API_KEY"
        if status == 429:
            return "[CLOUD ERROR] Groq rate limit hit. Wait a moment."
        return f"[CLOUD ERROR] HTTP {status}: {e}"
    except Exception as e:
        return f"[CLOUD ERROR] {e}"


def _estimate_cost(provider: str, prompt: str, max_tokens: int = 512) -> float:
    """
    Rough cost estimate in USD for a cloud call.
    Used by task manager to attach metadata to enqueued tasks.
    """
    model_key = provider.lower()
    # try to find matching model
    rate = _COST_PER_1K.get(model_key, 0.0002)
    # rough token estimate: 1 token ≈ 4 chars
    prompt_tokens = len(prompt) / 4
    total_tokens = prompt_tokens + max_tokens
    return (total_tokens / 1000) * rate
