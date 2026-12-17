"""All assistants by name."""

from assistant.agents import calendar_agent, knowledge_agents, personal, task_agent
from assistant.agents.base import AgentDef
from assistant.core.errors import NotFound

AGENTS: dict[str, AgentDef] = {a.name: a for a in [
    personal.GENERAL, personal.PERSONALIZED, task_agent.AGENT, calendar_agent.AGENT, knowledge_agents.AGENT,
]}


class AgentRegistry:
    def __init__(self, agents: dict[str, AgentDef] | None = None):
        self.agents = dict(agents or AGENTS)

    def get(self, name: str) -> AgentDef:
        if name not in self.agents:
            raise NotFound(f"assistant {name!r} not found")
        return self.agents[name]

    def all(self) -> list[AgentDef]:
        return list(self.agents.values())
