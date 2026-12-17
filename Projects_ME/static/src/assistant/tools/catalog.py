"""Every tool any assistant can use, with its risk level."""


def catalog(registry) -> list[dict]:
    tools: dict[str, dict] = {}
    for agent in registry.all():
        for t in agent.tools:
            entry = tools.setdefault(t.name, {"name": t.name, "description": t.description, "risk": t.risk,
                                              "assistants": []})
            entry["assistants"].append(agent.name)
    return sorted(tools.values(), key=lambda t: t["name"])
