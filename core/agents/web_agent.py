import requests
from bs4 import BeautifulSoup

class WebAgent:
    def can_handle(self, step):
        return step.get("kind","").startswith("web") or "search" in step.get("query","").lower()

    def run(self, step):
        query = step.get("query", "")
        if not query:
            return {"ok": False, "error": "No query provided"}
        try:
            # simple DDG HTML search (lightweight)
            resp = requests.get(f"https://duckduckgo.com/html/?q={requests.utils.requote_uri(query)}", timeout=10)
            soup = BeautifulSoup(resp.text, "html.parser")
            links = []
            for a in soup.select("a.result__a")[:5]:
                title = a.get_text(strip=True)
                href = a.get('href')
                links.append(title)
            text = f"Top results (titles): {links}" if links else "No results found."
            return {"ok": True, "meta": {"quality": 0.75}, "text": text}
        except Exception as e:
            return {"ok": False, "error": str(e)}