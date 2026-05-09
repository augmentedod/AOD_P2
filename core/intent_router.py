# core/intent_router.py
"""
AOD — Intent Classification Router.

Changes from original:
- Now attempts Ollama-based classification first (more accurate)
- Falls back to keyword matching if Ollama unavailable/slow
- Adds "security" and "general" intent types
- Adds confidence handling
- Timeout-safe (Ollama call won't hang the UI)
- Deterministic outputs — always returns a valid Route
"""

from dataclasses import dataclass
from typing import Optional
import re

# Intent types supported
INTENTS = ("command", "learn", "explain", "retrieve", "automate", "security", "general")

# Domain keyword map
_DOMAIN_KEYS = {
    "mail":     ["email", "mail", "inbox", "gmail", "reply", "compose", "draft"],
    "system":   ["open", "launch", "screenshot", "volume", "brightness", "chrome", "browser"],
    "calendar": ["calendar", "meeting", "remind", "schedule", "appointment"],
    "web":      ["search", "find", "browse", "google", "site", "latest", "lookup"],
    "files":    ["file", "folder", "zip", "move", "rename", "download", "read"],
    "security": ["ping", "nmap", "port scan", "dns", "whois", "recon", "nslookup", "traceroute"],
    "memory":   ["remember", "recall", "forget", "memory", "note", "save this"],
    "time":     ["time", "date", "today", "news", "headline"],
    "code":     ["code", "script", "function", "debug", "run", "execute"],
}

# Keyword → intent mapping (ordered by priority)
_INTENT_KEYWORDS = {
    "command":  ["open", "launch", "set", "increase", "decrease", "send", "reply",
                 "draft", "delete", "run", "execute", "click", "start", "stop"],
    "learn":    ["remember", "note", "save", "store", "memorize"],
    "retrieve": ["search", "find", "lookup", "latest", "show me", "what is",
                 "tell me", "get", "fetch", "recall"],
    "automate": ["remind", "tomorrow", "every", "daily", "schedule", "when",
                 "repeat", "always"],
    "security": ["ping", "nmap", "port", "dns", "whois", "recon", "scan",
                 "nslookup", "traceroute", "firewall"],
    "explain":  ["how", "why", "explain", "what does", "describe", "difference",
                 "compare", "meaning", "definition"],
}


@dataclass
class Route:
    intent: str
    confidence: float  # 0.0 – 1.0
    domains: list
    text: str
    method: str  # "llm" | "keyword"


def _keyword_route(utterance: str) -> Route:
    """Fallback: classify intent using keyword matching."""
    u = utterance.lower().strip()

    detected_intent = "general"
    for intent, keywords in _INTENT_KEYWORDS.items():
        if any(kw in u for kw in keywords):
            detected_intent = intent
            break

    domains = [d for d, ws in _DOMAIN_KEYS.items() if any(w in u for w in ws)]
    if not domains:
        domains = ["system"]

    return Route(
        intent=detected_intent,
        confidence=0.6,  # keyword match is less certain
        domains=domains,
        text=utterance,
        method="keyword",
    )


def _llm_route(utterance: str, timeout: int = 5) -> Optional[Route]:
    """
    Try to classify intent using local Ollama model.
    Returns None if Ollama is unavailable or times out.
    """
    try:
        import subprocess
        classification_prompt = (
            f"Classify this user message into exactly ONE of these categories:\n"
            f"command, learn, explain, retrieve, automate, security, general\n\n"
            f"Rules:\n"
            f"- command = user wants to DO something (open, send, run)\n"
            f"- learn = user wants to SAVE or remember something\n"
            f"- explain = user wants to UNDERSTAND something\n"
            f"- retrieve = user wants to FIND or SEARCH for something\n"
            f"- automate = user wants to SCHEDULE or REPEAT something\n"
            f"- security = user wants network/security tools (ping, nmap, dns)\n"
            f"- general = anything else\n\n"
            f"Message: \"{utterance}\"\n\n"
            f"Reply with ONLY the category name. No explanation."
        )
        res = subprocess.run(
            ["ollama", "run", "llama3", classification_prompt],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        raw = (res.stdout or "").strip().lower()
        # Extract first word that matches a valid intent
        for word in re.split(r'\W+', raw):
            if word in INTENTS:
                domains = [d for d, ws in _DOMAIN_KEYS.items()
                           if any(w in utterance.lower() for w in ws)]
                if not domains:
                    domains = ["system"]
                return Route(
                    intent=word,
                    confidence=0.85,
                    domains=domains,
                    text=utterance,
                    method="llm",
                )
    except Exception:
        pass
    return None


def route(utterance: str, use_llm: bool = True) -> Route:
    """
    Classify utterance into an intent Route.

    Args:
        utterance: Raw user input string.
        use_llm:   Whether to attempt Ollama classification first.
                   Set False in tests or when speed is critical.

    Returns:
        Route with intent, confidence, domains, text, method.
    """
    if not utterance or not utterance.strip():
        return Route(
            intent="general",
            confidence=1.0,
            domains=["system"],
            text=utterance,
            method="keyword",
        )

    # Try LLM classification first (fast timeout = 5s, won't block UI)
    if use_llm:
        llm_result = _llm_route(utterance)
        if llm_result:
            return llm_result

    # Fallback to keyword matching
    return _keyword_route(utterance)


# Backwards compatibility — keep old function name working
def route_intent_classify(utterance: str) -> str:
    """Returns just the intent string. For simple callers."""
    return route(utterance, use_llm=False).intent
