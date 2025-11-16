import re
from actions import open_app, run_shell, web_search
from tools_gold import gold_rate

def route_intent(text: str) -> str:
    s = text.strip().lower()

    # open app
    m = re.match(r'^(open|launch)\s+(.+)$', s)
    if m:
        app = m.group(2)
        return open_app(app)

    # gold rate
    m = re.match(r'^(gold|gold rate|gold price)(?:\s+in\s+(.+))?$', s)
    if m:
        city = m.group(2) or "Allahabad"
        return gold_rate(city)

    # web search
    m = re.match(r'^(search|google|web)\s+(.+)$', s)
    if m:
        q = m.group(2)
        return web_search(q)

    # shell (explicit)
    if s.startswith("shell:"):
        return run_shell(text.split(":",1)[1].strip())

    return "(no intent match)"
