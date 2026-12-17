"""One entry point (/v1/ask): pick the best assistant by keywords, then run it."""

import re

KEYWORDS = {
    "task": ["task", "todo", "to-do", "remind", "deadline", "complete", "priority", "prioritise", "prioritize"],
    "calendar": ["calendar", "meeting", "event", "schedule", "free", "slot", "busy", "clash", "tomorrow", "book"],
    "docs": ["document", "file", "report", "pdf", "according to", "plan", "policy", "cite"],
    "personalized": ["remember", "my name", "i like", "i prefer", "birthday", "forget", "profile"],
}


def route(message: str, allowed: list[str] | None = None) -> str:
    """Return the assistant whose keywords appear most often; 'general' if none match."""
    text = message.lower()
    scores = {name: sum(len(re.findall(r"\b" + re.escape(w), text)) for w in words)
              for name, words in KEYWORDS.items() if not allowed or name in allowed}
    best = max(scores, key=lambda n: scores[n], default=None)
    return best if best and scores[best] > 0 else "general"


def ask(container, message: str, conversation_id: str | None = None, assistants: list[str] | None = None,
        write_mode: str | None = None) -> dict:
    name = route(message, assistants)
    agent = container.agents.get(name)
    result = container.runner.run(agent, message, conversation_id=conversation_id, write_mode=write_mode)
    return {"run_id": result.run_id, "route": name, "reply": result.reply, "result": result.to_dict()}
