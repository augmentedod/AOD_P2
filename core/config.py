# core/config.py
"""
AOD — Architectural constants and default configuration.

NOTE: This file holds hardcoded defaults and structural config.
      Runtime/secret config (API keys, model names, paths) lives in v2/settings.py
      which loads from .env.

      Relation:
        config.py  → architectural constants  (what AOD IS)
        settings.py → runtime parameters      (how AOD RUNS right now)
"""

from dataclasses import dataclass, field
from typing import Literal


# ---------------------------------------------------------------------------
# Mode type
# ---------------------------------------------------------------------------
ModeType = Literal["free-first", "auto", "paid-only", "local-only"]


# ---------------------------------------------------------------------------
# Main config dataclass
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class AODConfig:
    # Routing mode:
    #   free-first  → try local (Ollama) first, fall back to cloud if weak
    #   auto        → pick best model per query type automatically
    #   paid-only   → always use cloud (Groq / HF)
    #   local-only  → never hit cloud, even if local fails
    mode: ModeType = "free-first"

    # Whether AOD asks for confirmation before taking system actions
    # (opening apps, running shell commands, etc.)
    confirm_actions: bool = True

    # Primary local model name (must be pulled in Ollama)
    default_model: str = "llama3"

    # Cloud fallback model (Groq)
    fallback_model: str = "llama-3.1-8b-instant"

    # Whether semantic memory (SQLite + embeddings) is active
    enable_memory: bool = True

    # How many conversation turns to keep in rolling context window.
    # Each "turn" = 1 user message + 1 assistant message = 2 messages.
    # Adjust based on available RAM / context window of your local model.
    max_history_messages: int = 10

    # Whether to enable the proactive background loop
    # (news updates, reminders, etc.)
    enable_proactive: bool = False

    # Logging level: "DEBUG" | "INFO" | "WARNING" | "ERROR"
    log_level: str = "INFO"

    # Whether to print colored output in terminal
    colored_output: bool = True


# ---------------------------------------------------------------------------
# Module-level singleton — import this everywhere
# ---------------------------------------------------------------------------
AOD_CONFIG = AODConfig()


# ---------------------------------------------------------------------------
# Optional: allow runtime override via dict (useful for tests)
# ---------------------------------------------------------------------------
def make_config(**overrides) -> AODConfig:
    """
    Create a custom AODConfig with overrides.
    Useful in tests or for per-session config changes.

    Example:
        cfg = make_config(mode="local-only", max_history_messages=4)
    """
    import dataclasses
    return dataclasses.replace(AOD_CONFIG, **overrides)
