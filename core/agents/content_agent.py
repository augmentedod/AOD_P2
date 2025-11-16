class ContentAgent:
    def can_handle(self, step):
        return step.get("kind","").startswith("content") or "summarize" in step.get("query","").lower() or "draft" in step.get("query","").lower()

    def run(self, step):
        text = step.get("query", "") or step.get("input","")
        # simple summarization / echo fallback
        if len(text) > 120:
            out = text[:120].strip() + "..."
        else:
            out = text
        return {"ok": True, "meta": {"quality": 0.9}, "text": out}