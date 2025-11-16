import os, requests, json

# Try using Groq API first
def ask_cloud(prompt: str):
    groq_key = os.getenv("GROQ_API_KEY")
    if not groq_key:
        return "[CLOUD ERROR] Missing GROQ_API_KEY"

    headers = {
        "Authorization": f"Bearer {groq_key}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": "llama-3.1-8b-instant",
        "messages": [
            {"role": "system", "content": "You are AOD, an advanced hybrid AI assistant built by Indian students."},
            {"role": "user", "content": prompt}
        ]
    }

    try:
        res = requests.post("https://api.groq.com/openai/v1/chat/completions",
                            headers=headers, json=payload, timeout=60)
        data = res.json()
        return data.get("choices", [{}])[0].get("message", {}).get("content", "[CLOUD ERROR: Empty response]")
    except Exception as e:
        return f"[CLOUD ERROR] {e}"
