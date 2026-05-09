# v2/aod_hybrid.py
"""
AOD — Hybrid routing: Local (Ollama) → Cloud (Groq) fallback.

Changes from original:
- Integrates ConversationManager for persistent rolling context
- Both local and cloud calls receive conversation history
- History is updated after every successful response
- Backward compatible — ask_hybrid(prompt) API unchanged
- Provider override parsing preserved
"""

import re
from typing import Optional

from aod_local_model import ask_ollama
from aod_cloud_multi import ask_cloud

# Conversation history — shared across all hybrid calls in the session
try:
    from core.conversation import get_shared_conversation
    _conv = get_shared_conversation()
except ImportError:
    # Fallback: no history if core not in path
    _conv = None

FALLBACK_TRIGGERS = [
    "i don't know",
    "not sure",
    "unknown",
    "[local error]",
    "error",
    "failed",
    "i cannot",
    "i'm not able",
]

# Minimum response length to consider local answer "good"
_MIN_RESPONSE_LEN = 8


def _parse_override(text: str):
    """
    Parse local:/cloud: prefix.
    Returns (mode, core_prompt) where mode is "local", "cloud", or None.
    """
    s = text.strip()
    # strip leading "AOD> " if copy-pasted from terminal
    s = re.sub(r'^(?:aod>\s*)', '', s, flags=re.IGNORECASE)
    m = re.match(r'^(cloud|local)\s*:\s*(.*)$', s, re.IGNORECASE)
    if m:
        return m.group(1).lower(), m.group(2).strip()
    return None, s


def _is_low_confidence(response: str) -> bool:
    """Return True if local model response seems weak / uncertain."""
    if not response or len(response.strip()) < _MIN_RESPONSE_LEN:
        return True
    low = response.lower()
    return any(t in low for t in FALLBACK_TRIGGERS)


def ask_hybrid(q: str, use_history: bool = True) -> str:
    """
    Route a query through local → cloud fallback.

    Args:
        q:           User query string (may include cloud:/local: prefix).
        use_history: Whether to include conversation history in the call.
                     Set False for one-off queries (e.g. intent classification).

    Returns:
        Response string prefixed with [LOCAL] or [CLOUD].
    """
    mode, prompt = _parse_override(q)

    # Get history if available and requested
    history = None
    if use_history and _conv is not None and not _conv.is_empty():
        history = _conv.get_messages()

    # --- Forced cloud ---
    if mode == "cloud":
        response = ask_cloud(prompt, history=history)
        _update_history(prompt, response, use_history)
        return f"[CLOUD] {response}"

    # --- Forced local ---
    if mode == "local":
        response = ask_ollama(prompt, history=history)
        _update_history(prompt, response, use_history)
        return f"[LOCAL] {response}"

    # --- Auto: local first, cloud fallback ---
    local_response = ask_ollama(prompt, history=history)

    if not _is_low_confidence(local_response):
        _update_history(prompt, local_response, use_history)
        return f"[LOCAL] {local_response}"

    # Local was weak — escalate to cloud
    cloud_response = ask_cloud(prompt, history=history)
    _update_history(prompt, cloud_response, use_history)
    return f"[CLOUD] {cloud_response}"


def _update_history(user_prompt: str, response: str, enabled: bool) -> None:
    """
    Add the user prompt and assistant response to shared conversation history.
    Strips [LOCAL] / [CLOUD] prefix from response before storing.
    Skips update if history is disabled or conv manager unavailable.
    """
    if not enabled or _conv is None:
        return
    # Clean response prefix
    clean_response = re.sub(r'^\[(LOCAL|CLOUD)\]\s*', '', response).strip()
    # Also strip error markers before saving
    if clean_response.startswith("[LOCAL ERROR]") or clean_response.startswith("[CLOUD ERROR]"):
        return  # Don't poison history with error messages
    _conv.add_user(user_prompt)
    _conv.add_assistant(clean_response)
