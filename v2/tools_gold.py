import os, requests

def gold_rate(city: str = "Allahabad") -> str:
    """
    Pluggable gold tool.
    Set env vars if you have any free API:
      GOLD_API_URL, GOLD_API_KEY, GOLD_API_CITY_PARAM (optional)
    If not set, returns a friendly message + hint.
    """
    base = os.getenv("GOLD_API_URL")
    key  = os.getenv("GOLD_API_KEY")
    city_param = os.getenv("GOLD_API_CITY_PARAM", "city")
    if not base or not key:
        return ("No gold API configured.\n"
                "Tip: export GOLD_API_URL, GOLD_API_KEY to enable live rates.\n"
                "Meanwhile, use: AOD> search gold rate <city> (opens browser)")
    try:
        params = {city_param: city, "apikey": key}
        r = requests.get(base, params=params, timeout=12)
        r.raise_for_status()
        data = r.json()
        return f"Gold rate {city}: {data}"
    except Exception as e:
        return f"[gold error] {e}"
