class MailAgent:
    def can_handle(self, step):
        q = step.get("query","").lower()
        return step.get("kind","").startswith("mail") or "mail" in q or "gmail" in q

    def run(self, step):
        q = step.get("query","").lower()
        if "unread" in q or "inbox" in q or "list" in q:
            return {"ok": True, "meta": {"quality": 0.8}, "text": "Placeholder: 0 unread messages."}
        if "reply" in q or "send" in q or "draft" in q:
            return {"ok": True, "meta": {"quality": 0.75}, "text": "Placeholder: Draft prepared. Confirm to send."}
        return {"ok": True, "meta": {"quality": 0.6}, "text": "MailAgent placeholder response."}
