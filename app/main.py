# app/main.py — AOD Mission Engine starter (safe, will fallback if core missing)

def fallback_loop():
    print("⚠️ Core modules not found — running fallback test loop.")
    print("Type 'exit' to quit.")
    while True:
        q = input("🗣️ Prompt → ").strip()
        if not q: 
            continue
        if q.lower() in ("exit","quit","q"):
            print("Bye.")
            break
        # very simple echo behavior for quick testing
        print("Echo:", q)

def main():
    try:
        # try to import your real core if present
        from core.intent_router import route
        from core.task_manager import TaskManager
        from core.agent_pool import AgentPool
        from agents.system_agent import SystemAgent
        from agents.mail_agent import MailAgent
        from agents.web_agent import WebAgent
        from agents.content_agent import ContentAgent

        print("🚀 AOD Mission Engine (real core) ready!")
        pool = AgentPool([SystemAgent(), MailAgent(), WebAgent(), ContentAgent()])
        manager = TaskManager(pool)

        while True:
            query = input("🗣️ Prompt → ").strip()
            if not query:
                continue
            if query.lower() in ("exit","quit","q"):
                print("👋 Bye — shutting down AOD.")
                break

            route_info = route(query)
            print(f"Intent: {route_info.intent} | Domains: {route_info.domains}")
            domain = route_info.domains[0]
            plan = [{"kind": f"{domain}.execute", "query": query, "raw": route_info.text}]
            results = manager.run_plan(plan)

            print("\n🧾 Result:")
            for r in results:
                text = r.get("text") or r.get("error") or "<no text>"
                print("-", text)
            print("-" * 40)
    except Exception as e:
        # if imports fail, drop into fallback echo loop
        print("⚠️ Could not load full core (", str(e), "). Running fallback loop.")
        fallback_loop()

if __name__ == "__main__":
    main()
