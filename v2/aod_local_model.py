# v2/aod_local_model.py
"""
AOD — Local model interface via Ollama.

Changes from original:
- ask_ollama() now accepts optional `history` parameter (list of dicts)
- History is injected as formatted text before the current prompt
- Backward compatible — calling ask_ollama(prompt) still works identically
"""

import subprocess
from typing import List, Optional

DEFAULT_MODEL = "llama3"   # must be pulled in Ollama

SYSTEM_PROMPT = (
    "You are AOD (Augmented Operations Developer) — a hybrid personal AI "
    "assistant that can reason AND take actions. "
    "NEVER expand AOD as Average Order Value. "
    "AOD is an AI assistant built by students in India. "
    "Answer concisely unless asked for details."
)


def _format_history_as_text(history: List[dict]) -> str:
    """
    Convert a list of {"role": ..., "content": ...} messages into
    plain text for injection into Ollama's raw prompt format.

    Skips system messages (already in SYSTEM_PROMPT).
    """
    lines = []
    for msg in history:
        role = msg.get("role", "user")
        content = msg.get("content", "").strip()
        if not content:
            continue
        if role == "system":
            continue  # system prompt handled separately
        label = "User" if role == "user" else "Assistant"
        lines.append(f"{label}: {content}")
    return "\n".join(lines)


def build_prompt(user: str, history: Optional[List[dict]] = None) -> str:
    """
    Build the full prompt string for Ollama.

    Structure:
        <SYSTEM_PROMPT>

        <conversation history as text>

        User: <current message>
        Assistant:
    """
    parts = [SYSTEM_PROMPT, ""]

    if history:
        hist_text = _format_history_as_text(history)
        if hist_text:
            parts.append(hist_text)
            parts.append("")  # blank line separator

    parts.append(f"User: {user}")
    parts.append("Assistant:")

    return "\n".join(parts)


def ask_ollama(
    prompt: str,
    model: str = DEFAULT_MODEL,
    timeout: int = 120,
    history: Optional[List[dict]] = None,
) -> str:
    """
    Send a prompt to the local Ollama model and return the response.

    Args:
        prompt:  Current user message.
        model:   Ollama model name (default: llama3).
        timeout: Subprocess timeout in seconds.
        history: Optional list of previous messages in OpenAI format
                 [{"role": "user"/"assistant", "content": "..."}].
                 If provided, conversation context is injected into prompt.

    Returns:
        Model response string, or "[LOCAL ERROR] ..." on failure.
    """
    full_prompt = build_prompt(prompt, history=history)
    try:
        res = subprocess.run(
            ["ollama", "run", model, full_prompt],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        output = (res.stdout or "").strip()
        if not output and res.stderr:
            return f"[LOCAL ERROR] {res.stderr.strip()}"
        return output
    except FileNotFoundError:
        return "[LOCAL ERROR] Ollama not found. Is it installed and in PATH?"
    except subprocess.TimeoutExpired:
        return f"[LOCAL ERROR] Ollama timed out after {timeout}s"
    except Exception as e:
        return f"[LOCAL ERROR] {e}"
