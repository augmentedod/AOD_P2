import subprocess

DEFAULT_MODEL = "llama3"   # you pulled it already

SYSTEM_PROMPT = (
    "You are AOD (Augmented Operations Developer) — a hybrid personal AI "
    "assistant that can reason AND take actions. "
    "NEVER expand AOD as Average Order Value. "
    "AOD is an AI assistant built by students in India. "
    "Answer concisely unless asked for details."
)

def build_prompt(user: str) -> str:
    # Simple instruction + user message. Works fine with Ollama's llama3.
    return f"{SYSTEM_PROMPT}\n\nUser: {user}\nAssistant:"

def ask_ollama(prompt: str, model: str = DEFAULT_MODEL, timeout: int = 120) -> str:
    try:
        res = subprocess.run(
            ["ollama", "run", model, build_prompt(prompt)],
            capture_output=True, text=True, timeout=timeout
        )
        return (res.stdout or "").strip()
    except Exception as e:
        return f"[LOCAL ERROR] {e}"
