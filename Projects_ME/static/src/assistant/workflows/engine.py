"""Workflows: a named list of steps the user defines once and runs many times.

    {"name": "weekly-review",
     "steps": [{"action": "task.create", "args": {"title": "Review {{inputs.project}}"}},
               {"action": "note.create", "args": {"title": "Notes for {{steps.0.title}}"}}]}

Rules: a workflow must be approved before it runs for real (any edit needs approval again);
`simulate` checks everything without changing data; if a step fails, earlier steps are undone.
"""

import re
from typing import Any

from pydantic import ValidationError

from assistant.core.errors import AppError, Conflict, NotFound
from assistant.database.models import Workflow, WorkflowRun
from assistant.repositories.base import Repo, to_dict
from assistant.workflows.actions import ACTIONS

TEMPLATE = re.compile(r"\{\{\s*([\w.]+)\s*\}\}")


def fill(value: Any, scope: dict) -> Any:
    """Replace {{inputs.x}} / {{steps.0.id}} inside strings (also inside lists and dicts)."""
    if isinstance(value, dict):
        return {k: fill(v, scope) for k, v in value.items()}
    if isinstance(value, list):
        return [fill(v, scope) for v in value]
    if not isinstance(value, str):
        return value

    def lookup(match: re.Match) -> str:
        current: Any = scope
        for part in match.group(1).split("."):
            current = current[int(part)] if isinstance(current, list) else current.get(part, "")
        return str(current)

    return TEMPLATE.sub(lookup, value)


def validate(definition: dict) -> list[str]:
    """Return a list of problems (empty = valid)."""
    errors = []
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,99}", str(definition.get("name", ""))):
        errors.append("name must be lowercase letters, digits and dashes")
    steps = definition.get("steps")
    if not isinstance(steps, list) or not steps:
        return [*errors, "steps must be a non-empty list"]
    for i, step in enumerate(steps):
        if step.get("action") not in ACTIONS:
            errors.append(f"step {i}: unknown action {step.get('action')!r}; known: {', '.join(ACTIONS)}")
    return errors


class WorkflowService:
    def __init__(self, container):
        self.c = container
        self.repo = Repo(container.db, Workflow)
        self.runs = Repo(container.db, WorkflowRun)

    def save(self, definition: dict) -> dict:
        if errors := validate(definition):
            raise AppError("; ".join(errors), code="invalid_workflow")
        existing = self.repo.all(name=definition["name"])
        if existing:  # an edit: needs approval again
            return to_dict(self.repo.update(existing[0].id, definition=definition, approved=False))
        return to_dict(self.repo.add(name=definition["name"], definition=definition))

    def get(self, name: str) -> Workflow:
        found = self.repo.all(name=name)
        if not found:
            raise NotFound(f"workflow {name!r} not found")
        return found[0]

    def all(self) -> list[dict]:
        return [to_dict(w) for w in self.repo.all(order_by=Workflow.name)]

    def approve(self, name: str) -> dict:
        return to_dict(self.repo.update(self.get(name).id, approved=True))

    def delete(self, name: str) -> None:
        wf = self.get(name)
        for run in self.runs.all(workflow_id=wf.id, limit=10_000):
            self.runs.delete(run.id)
        self.repo.delete(wf.id)

    def run_history(self, name: str) -> list[dict]:
        return [to_dict(r) for r in self.runs.all(workflow_id=self.get(name).id, order_by=WorkflowRun.created_at)]

    def simulate(self, name: str, inputs: dict | None = None) -> list[dict]:
        """Check each step's arguments; change nothing."""
        plan = []
        for i, step in enumerate(self.get(name).definition["steps"]):
            args = fill(step.get("args", {}), {"inputs": inputs or {}, "steps": [{}] * i})
            try:
                ACTIONS[step["action"]].args.model_validate(args)
                plan.append({"step": i, "action": step["action"], "args": args, "ok": True})
            except ValidationError as exc:
                plan.append({"step": i, "action": step["action"], "ok": False, "error": str(exc)})
        return plan

    def run(self, name: str, inputs: dict | None = None) -> dict:
        wf = self.get(name)
        if not wf.approved:
            raise Conflict("workflow is not approved")
        run = self.runs.add(workflow_id=wf.id)
        done: list[tuple[str, dict]] = []  # (action, result) for undo
        log: list[dict] = []
        try:
            for i, step in enumerate(wf.definition["steps"]):
                action = ACTIONS[step["action"]]
                args = fill(step.get("args", {}), {"inputs": inputs or {}, "steps": [r for _, r in done]})
                result = action.run(self.c, action.args.model_validate(args))
                done.append((step["action"], result))
                log.append({"step": i, "action": step["action"], "status": "done", "id": result.get("id")})
        except Exception as exc:
            log.append({"step": len(done), "status": "failed", "error": str(exc)[:500]})
            for action_name, result in reversed(done):  # undo in reverse order
                ACTIONS[action_name].undo(self.c, result)
                log.append({"action": action_name, "status": "undone", "id": result.get("id")})
            return to_dict(self.runs.update(run.id, status="failed", steps=log))
        return to_dict(self.runs.update(run.id, status="done", steps=log))
