from typing import List

class AgentPool:
    def __init__(self, agents: List):
        self.agents = agents

    def pick(self, step: dict):
        for agent in self.agents:
            try:
                if agent.can_handle(step):
                    return agent
            except Exception:
                continue
        raise RuntimeError(f"No agent found for step {step.get('kind')}")

    def execute(self, step: dict):
        agent = self.pick(step)
        return agent.run(step)