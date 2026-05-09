# core/conversation.py
"""
AOD — Conversation History Manager.

Provides a lightweight, memory-safe rolling context window.
No LangChain. No external deps. Pure Python.

Usage:
    from core.conversation import ConversationManager

    conv = ConversationManager(max_messages=10)
    conv.add_user("What is Python?")
    conv.add_assistant("Python is a high-level programming language.")

    # Get history for cloud API (list of dicts)
    history = conv.get_messages()

    # Get history as plain text for local model injection
    text = conv.get_as_text()

    # Clear session
    conv.clear()
"""

from dataclasses import dataclass, field
from typing import List, Literal
import threading

RoleType = Literal["user", "assistant", "system"]


@dataclass
class Message:
    role: RoleType
    content: str


class ConversationManager:
    """
    Thread-safe rolling conversation history.

    max_messages: maximum number of messages to keep (not turns).
                  1 turn = 1 user + 1 assistant = 2 messages.
                  Default 10 = 5 turns of context.

    system_prompt: optional system message prepended to every history export.
                   Does NOT count toward max_messages limit.
    """

    def __init__(self, max_messages: int = 10, system_prompt: str = ""):
        self._messages: List[Message] = []
        self.max_messages = max_messages
        self.system_prompt = system_prompt.strip()
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Write API
    # ------------------------------------------------------------------

    def add_user(self, content: str) -> None:
        """Append a user message and trim if needed."""
        with self._lock:
            self._messages.append(Message(role="user", content=content.strip()))
            self._trim()

    def add_assistant(self, content: str) -> None:
        """Append an assistant message and trim if needed."""
        with self._lock:
            self._messages.append(Message(role="assistant", content=content.strip()))
            self._trim()

    def add_system(self, content: str) -> None:
        """
        Append a mid-conversation system message.
        These count toward the max_messages limit.
        Use system_prompt parameter for persistent system messages instead.
        """
        with self._lock:
            self._messages.append(Message(role="system", content=content.strip()))
            self._trim()

    def clear(self) -> None:
        """Wipe all conversation history."""
        with self._lock:
            self._messages.clear()

    # ------------------------------------------------------------------
    # Read API
    # ------------------------------------------------------------------

    def get_messages(self) -> List[dict]:
        """
        Return history as a list of {"role": ..., "content": ...} dicts.
        Compatible with OpenAI/Groq chat completions API format.

        System prompt is prepended if set.
        """
        with self._lock:
            result = []
            if self.system_prompt:
                result.append({"role": "system", "content": self.system_prompt})
            for m in self._messages:
                result.append({"role": m.role, "content": m.content})
            return result

    def get_as_text(self, user_label: str = "User", assistant_label: str = "Assistant") -> str:
        """
        Return history as plain text — for injecting into local model prompts.

        Format:
            User: ...
            Assistant: ...
            User: ...
        """
        with self._lock:
            lines = []
            if self.system_prompt:
                lines.append(f"[System]: {self.system_prompt}")
            for m in self._messages:
                label = {
                    "user": user_label,
                    "assistant": assistant_label,
                    "system": "System",
                }.get(m.role, m.role.title())
                lines.append(f"{label}: {m.content}")
            return "\n".join(lines)

    def last_user_message(self) -> str:
        """Return the most recent user message content, or empty string."""
        with self._lock:
            for m in reversed(self._messages):
                if m.role == "user":
                    return m.content
            return ""

    def is_empty(self) -> bool:
        with self._lock:
            return len(self._messages) == 0

    def message_count(self) -> int:
        with self._lock:
            return len(self._messages)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _trim(self) -> None:
        """
        Keep only the latest max_messages messages.
        Called internally after every append (lock already held by caller).

        Trim strategy: remove oldest messages first.
        We always keep pairs (user+assistant) where possible to avoid
        orphaned messages confusing the model — but simple slice is fine
        for most cases.
        """
        if len(self._messages) > self.max_messages:
            excess = len(self._messages) - self.max_messages
            self._messages = self._messages[excess:]


# ------------------------------------------------------------------
# Module-level shared instance
# Used by aod_hybrid.py as the default session history.
# Can be replaced / reset per session as needed.
# ------------------------------------------------------------------
from core.config import AOD_CONFIG as _cfg

_shared_conversation = ConversationManager(
    max_messages=_cfg.max_history_messages,
    system_prompt=(
        "You are AOD (Augmented Operations Developer) — a hybrid personal AI assistant "
        "built by students in India. You can reason AND take actions. "
        "NEVER expand AOD as Average Order Value. "
        "Answer concisely unless asked for details."
    )
)


def get_shared_conversation() -> ConversationManager:
    """Return the module-level shared conversation instance."""
    return _shared_conversation


def reset_shared_conversation() -> None:
    """Clear shared conversation history (e.g. on 'new session' command)."""
    _shared_conversation.clear()
