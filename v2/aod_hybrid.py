import re
from aod_local_model import ask_ollama
from aod_cloud_multi import ask_cloud   # <— changed

FALLBACK_TRIGGERS = ["i don't know","not sure","unknown","[local error]","error","failed"]

def _parse_override(text: str):
    s = text.strip()
    m = re.match(r'^(?:aod>\s*)?(cloud|local)\s*:\s*(.*)$', s, re.IGNORECASE)
    if m:
        return m.group(1).lower(), m.group(2)
    return None, s

def ask_hybrid(q: str) -> str:
    mode, prompt = _parse_override(q)
    if mode == "cloud":
        return f"[CLOUD] {ask_cloud(prompt)}"
    if mode == "local":
        return f"[LOCAL] {ask_ollama(prompt)}"
    # auto: local → cloud fallback
    local = (ask_ollama(prompt) or "").strip()
    low_conf = (len(local) < 5) or any(t in local.lower() for t in FALLBACK_TRIGGERS)
    if not low_conf:
        return f"[LOCAL] {local}"
    return f"[CLOUD] {ask_cloud(prompt)}"
