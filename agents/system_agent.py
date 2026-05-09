# agents/system_agent.py
"""
AOD SystemAgent — handles app launching and basic system commands.
Now cross-platform: macOS, Windows, Linux.
"""

try:
    from core.platform_utils import open_app, open_url
except ImportError:
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    from core.platform_utils import open_app, open_url


class SystemAgent:
    def can_handle(self, step: dict) -> bool:
        q = step.get("query", "").lower()
        kind = step.get("kind", "").lower()
        return (
            kind.startswith("system")
            or any(k in q for k in ("open ", "launch ", "browser", "chrome", "firefox", "spotify"))
        )

    def run(self, step: dict) -> dict:
        q = step.get("query", "").lower().strip()

        try:
            # URL open
            if "open http" in q or "open www" in q:
                parts = q.split()
                url = next((p for p in parts if p.startswith(("http", "www"))), None)
                if url:
                    msg = open_url(url)
                    return {"ok": True, "meta": {"quality": 0.9}, "text": msg}

            # Browser shortcuts
            if "open chrome" in q:
                msg = open_app("Google Chrome")
                return {"ok": True, "meta": {"quality": 0.9}, "text": msg}

            if "open browser" in q or "open firefox" in q:
                msg = open_app("Firefox")
                return {"ok": True, "meta": {"quality": 0.9}, "text": msg}

            # Generic: "open <AppName>"
            if q.startswith("open ") or q.startswith("launch "):
                prefix = "open " if q.startswith("open ") else "launch "
                app_name = q[len(prefix):].strip().title()
                msg = open_app(app_name)
                return {
                    "ok": "❌" not in msg,
                    "meta": {"quality": 0.9 if "❌" not in msg else 0.3},
                    "text": msg
                }

            # Fallback echo for unrecognized system queries
            return {
                "ok": True,
                "meta": {"quality": 0.5},
                "text": f"SystemAgent: not sure how to handle '{q}'. Try 'open <AppName>'."
            }

        except Exception as e:
            return {"ok": False, "error": str(e)}
