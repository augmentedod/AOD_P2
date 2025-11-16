from dataclasses import dataclass

@dataclass
class Reflection:
    decision: str  # continue | retry | stop
    note: str

def reflect(result: dict) -> Reflection:
    ok = result.get("ok", False)
    quality = result.get("meta", {}).get("quality", 0.6)
    if not ok or quality < 0.5:
        return Reflection("retry", "Low-quality result, retrying...")
    elif 0.5 <= quality < 0.8:
        return Reflection("continue", "Acceptable result, continue.")
    return Reflection("continue", "High-quality output. Proceed.")