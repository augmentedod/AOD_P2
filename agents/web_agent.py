# core/agents/web_agent.py
"""
AOD — Web Search Agent.

Changes from original:
- Uses DuckDuckGo Instant Answer API (no API key, no Selenium)
- Falls back to DuckDuckGo HTML scraping if API returns nothing
- Timeout handling on all requests
- Result cleaning and lightweight summarization
- Preserves existing can_handle() / run() interface
"""

import requests
from typing import List, Dict, Optional
import re
import html

_DDG_API_URL = "https://api.duckduckgo.com/"
_DDG_HTML_URL = "https://html.duckduckgo.com/html/"
_TIMEOUT = 10


def _clean_text(text: str) -> str:
    """Remove HTML entities, tags, and extra whitespace."""
    text = html.unescape(text or "")
    text = re.sub(r'<[^>]+>', '', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def _ddg_instant_answer(query: str) -> Optional[str]:
    """
    Try DuckDuckGo Instant Answer API.
    Returns a clean summary string or None if no useful result.
    """
    try:
        params = {
            "q": query,
            "format": "json",
            "no_html": "1",
            "skip_disambig": "1",
            "no_redirect": "1",
        }
        r = requests.get(_DDG_API_URL, params=params, timeout=_TIMEOUT)
        r.raise_for_status()
        data = r.json()

        # Abstract (Wikipedia-style summary)
        abstract = _clean_text(data.get("AbstractText", ""))
        if abstract and len(abstract) > 30:
            source = data.get("AbstractSource", "")
            return f"{abstract} (Source: {source})" if source else abstract

        # Answer (calculator, definitions, etc.)
        answer = _clean_text(data.get("Answer", ""))
        if answer:
            return answer

        # Related topics
        topics = data.get("RelatedTopics", [])
        results = []
        for topic in topics[:4]:
            if isinstance(topic, dict):
                text = _clean_text(topic.get("Text", ""))
                if text:
                    results.append(f"• {text}")
        if results:
            return "\n".join(results)

    except Exception:
        pass
    return None


def _ddg_html_search(query: str) -> List[str]:
    """
    Scrape DuckDuckGo HTML results page.
    Returns list of result title strings.
    Fallback for when Instant Answer API returns nothing.
    """
    try:
        from bs4 import BeautifulSoup
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (compatible; AOD-Agent/1.0)"
            )
        }
        r = requests.post(
            _DDG_HTML_URL,
            data={"q": query},
            headers=headers,
            timeout=_TIMEOUT,
        )
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        titles = []
        for a in soup.select("a.result__a")[:5]:
            t = _clean_text(a.get_text())
            if t:
                titles.append(t)
        return titles
    except ImportError:
        return []
    except Exception:
        return []


class WebAgent:
    """Handles web search queries without browser automation."""

    def can_handle(self, step: dict) -> bool:
        q = step.get("query", "").lower()
        kind = step.get("kind", "").lower()
        return (
            kind.startswith("web")
            or "search" in q
            or "google" in q
            or "find" in q
            or "lookup" in q
            or "latest" in q
        )

    def run(self, step: dict) -> dict:
        query = (step.get("query") or step.get("prompt") or "").strip()

        # Strip common prefixes users type
        for prefix in ("search", "google", "web", "find", "lookup"):
            if query.lower().startswith(prefix + " "):
                query = query[len(prefix):].strip()
                break

        if not query:
            return {"ok": False, "error": "No search query provided"}

        # 1) Try Instant Answer API
        instant = _ddg_instant_answer(query)
        if instant:
            return {
                "ok": True,
                "meta": {"quality": 0.85, "source": "ddg_instant"},
                "text": instant,
            }

        # 2) Fallback: HTML scrape
        titles = _ddg_html_search(query)
        if titles:
            summary = f"Top results for '{query}':\n" + "\n".join(
                f"{i+1}. {t}" for i, t in enumerate(titles)
            )
            return {
                "ok": True,
                "meta": {"quality": 0.7, "source": "ddg_html"},
                "text": summary,
            }

        # 3) Nothing found
        return {
            "ok": False,
            "error": f"No results found for '{query}'. Try rephrasing.",
        }
