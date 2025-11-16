import os, shlex, subprocess

class SystemAgent:
    def can_handle(self, step):
        return step.get("kind", "").startswith("system") or step.get("kind","").endswith(".execute") and ("open" in step.get("query","").lower() or "launch" in step.get("query","").lower())

    def run(self, step):
        # safe: map simple commands to local system actions
        q = step.get("query","").lower()
        # simple quick mapping (expand as needed)
        if "open chrome" in q or "open browser" in q:
            try:
                # macOS: open default browser
                subprocess.Popen(["open", "-a", "Google Chrome"])
                return {"ok": True, "meta": {"quality": 0.9}, "text": "Opened Google Chrome (if installed)."}
            except Exception as e:
                return {"ok": False, "error": str(e)}
        # fallback: echo
        return {"ok": True, "meta": {"quality": 0.6}, "text": f"SystemAgent would run: {q}"}