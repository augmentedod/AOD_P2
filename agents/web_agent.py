from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
import time, os

class WebAgent:
    def can_handle(self, step):
        q = step.get("query","").lower()
        return (
            step.get("kind","").startswith("web")
            or "search" in q 
            or "google" in q
            or "brave" in q
            or "open website" in q
        )

    def run(self, step):
        query = step.get("query","")

        # Brave Browser path (Mac)
        brave_path = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"
        if not os.path.exists(brave_path):
            return {"ok": False, "error": "Brave not found in /Applications."}

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=False,  # set True if you don't want UI
                    executable_path=brave_path,
                )
                page = browser.new_page()

                # If user said “search ...”
                if query.startswith("search"):
                    q = query.replace("search", "").strip()
                    google = f"https://www.google.com/search?q={q.replace(' ','+')}"
                    page.goto(google)
                    try:
                        page.wait_for_selector("h3", timeout=8000)
                    except Exception:
                        return {"ok": True, "text": "Opened Google search, but results not rendered in time."}

                    titles = page.query_selector_all("h3")[:5]
                    results = [t.inner_text() for t in titles]
                    browser.close()

                    return {
                        "ok": True,
                        "meta": {"quality": 0.9},
                        "text": " | ".join(results),
                        "results": results
                    }

                # If user said “open <website>”
                if "open" in query:
                    parts = query.split()
                    if len(parts) >= 2:
                        site = parts[-1]
                        if not site.startswith("http"):
                            site = "https://" + site
                        page.goto(site)
                        browser.close()
                        return {"ok": True, "meta": {"quality": 0.9}, "text": f"Opened {site}"}

                browser.close()
                return {"ok": True, "text": "Brave launched but no specific action was matched."}

        except PWTimeout as e:
            return {"ok": False, "error": f"Timeout: {str(e)}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}
