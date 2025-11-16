# agents/time_agent.py
from datetime import datetime
import requests
import xml.etree.ElementTree as ET

class TimeAgent:
    def can_handle(self, step):
        q = (step.get("query","") or "").lower()
        return any(x in q for x in ["time", "date", "day", "news", "headline", "headlines"])

    def run(self, step):
        q = (step.get("query","") or "").lower()

        # TIME
        if "time" in q and "date" not in q:
            try:
                now = datetime.now().strftime("%I:%M %p")
                return {"ok": True, "text": f"Current time is {now}"}
            except Exception as e:
                return {"ok": False, "error": f"time error: {e}"}

        # DATE
        if "date" in q:
            try:
                today = datetime.now().strftime("%d %B %Y")
                return {"ok": True, "text": f"Today's date is {today}"}
            except Exception as e:
                return {"ok": False, "error": f"date error: {e}"}

        # NEWS: Google News RSS (no API key)
        if "news" in q or "headline" in q or "headlines" in q:
            try:
                # default: India English. Change `gl`/`ceid` for other countries.
                rss_url = "https://news.google.com/rss?hl=en-IN&gl=IN&ceid=IN:en"
                resp = requests.get(rss_url, timeout=6)
                resp.raise_for_status()
                text = resp.text.strip()
                if not text:
                    return {"ok": False, "error": "empty RSS response"}
                root = ET.fromstring(text)
                # RSS items are under channel/item
                items = root.findall(".//item")
                headlines = []
                for it in items[:10]:  # fetch more then filter top unique 5
                    t = it.findtext("title")
                    if not t:
                        continue
                    # Titles in Google RSS often contain " - SourceName" — keep full title for now
                    if t not in headlines:
                        headlines.append(t.strip())
                    if len(headlines) >= 5:
                        break
                if not headlines:
                    return {"ok": False, "error": "no headlines found in RSS"}
                body = "Top Google News headlines:\n- " + "\n- ".join(headlines)
                return {"ok": True, "text": body}
            except requests.exceptions.RequestException as e:
                return {"ok": False, "error": f"news fetch failed (network): {e}"}
            except ET.ParseError as e:
                return {"ok": False, "error": f"news parse failed: {e}"}
            except Exception as e:
                return {"ok": False, "error": f"news failed: {e}"}

        return {"ok": False, "error": "TimeAgent couldn't understand"}
