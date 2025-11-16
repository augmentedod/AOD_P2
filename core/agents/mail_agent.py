class MailAgent:
    def can_handle(self, step):
        return step.get("kind","").startswith("mail") or "mail" in step.get("query","").lower() or "gmail" in step.get("query","").lower()

    def run(self, step):
        # placeholder behavior
        q = step.get("query","")
        if "list" in q.lower() or "inbox" in q.lower() or "unread" in q.lower():
            return {"ok": True, "meta": {"quality": 0.8}, "text": "Found 0 unread messages (placeholder)."}
        if "reply" in q.lower() or "send" in q.lower():
            return {"ok": True, "meta": {"quality": 0.7}, "text": "Draft prepared (placeholder). Confirmation required to send."}
        return {"ok": True, "meta": {"quality": 0.6}, "text": "MailAgent placeholder response."}