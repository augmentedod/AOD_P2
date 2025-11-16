class ContentAgent:
    def can_handle(self, step):
        q = step.get("query","").lower()
        return step.get("kind","").startswith("content") or any(k in q for k in ("summarize","draft","write","explain"))

    def run(self, step):
        text = step.get("query","") or step.get("input","")
        if not text:
            return {"ok": False, "error": "No text provided"}
        # trivial summarization / echo
        if len(text) > 150:
            out = text[:150].strip() + "..."
        else:
            out = text
        return {"ok": True, "meta": {"quality": 0.9}, "text": out}
