"""What a workflow step can do. Each action has: argument shape, run function, undo function."""

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from assistant.domain.schemas import EventIn, NoteIn, TaskIn


@dataclass
class Action:
    args: type[BaseModel]
    run: Any  # (container, args) -> dict with an "id"
    undo: Any = None  # (container, result) -> None


ACTIONS: dict[str, Action] = {
    "task.create": Action(TaskIn, lambda c, a: c.tasks.create(a, actor="workflow"),
                          lambda c, r: c.tasks.delete(r["id"], actor="workflow")),
    "note.create": Action(NoteIn, lambda c, a: c.notes.create(a, actor="workflow"),
                          lambda c, r: c.notes.delete(r["id"], actor="workflow")),
    "event.create": Action(EventIn, lambda c, a: c.calendar.create(a, actor="workflow"),
                           lambda c, r: c.calendar.delete(r["id"], actor="workflow")),
}
