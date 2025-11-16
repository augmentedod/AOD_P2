import subprocess, shlex

class SystemAgent:
    def can_handle(self, step):
        q = step.get("query","").lower()
        # handle simple system commands / open browser
        return step.get("kind","").startswith("system") or any(k in q for k in ("open","launch","browser","chrome"))

    def run(self, step):
        q = step.get("query","").lower()
        try:
            if "open chrome" in q or "open browser" in q:
                subprocess.Popen(["open", "-a", "Google Chrome"])
                return {"ok": True, "meta": {"quality": 0.9}, "text": "Tried to open Google Chrome."}
            # generic safe echo for other commands
            return {"ok": True, "meta": {"quality": 0.7}, "text": f"SystemAgent would run: {q}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}
