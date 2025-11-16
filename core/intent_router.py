from dataclasses import dataclass

INTENTS = ("Command", "Learn", "Explain", "Automate", "Retrieve")

@dataclass
class Route:
    intent: str
    domains: list
    text: str

KEYS = {
    "mail": ["email", "mail", "inbox", "gmail", "reply", "compose", "draft"],
    "system": ["open", "launch", "screenshot", "volume", "brightness", "chrome", "browser"],
    "calendar": ["calendar", "meeting", "remind", "schedule"],
    "web": ["search", "find", "browse", "google", "site", "latest"],
    "files": ["file", "folder", "zip", "move", "rename", "download"],
}

def route(utterance: str) -> Route:
    u = utterance.lower().strip()
    intent = "Explain"

    if any(w in u for w in ["open", "launch", "set", "increase", "decrease", "send", "reply", "draft"]):
        intent = "Command"
    elif any(w in u for w in ["remember", "note", "save"]):
        intent = "Learn"
    elif any(w in u for w in ["remind", "tomorrow", "every", "daily", "schedule"]):
        intent = "Automate"
    elif any(w in u for w in ["search", "find", "lookup", "latest", "show me"]):
        intent = "Retrieve"

    domains = [d for d, ws in KEYS.items() if any(w in u for w in ws)]
    if not domains:
        domains = ["system"]

    return Route(intent, domains, utterance)

