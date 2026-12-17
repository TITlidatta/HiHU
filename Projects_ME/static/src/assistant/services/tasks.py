"""Task rules: create, update, complete, prioritise."""

from typing import Any

from assistant.core.clock import now
from assistant.database.models import Task
from assistant.domain.enums import PRIORITY_RANK
from assistant.domain.schemas import TaskIn, TaskUpdate
from assistant.repositories.base import Repo, to_dict
from assistant.safety.audit import Audit


class TaskService:
    def __init__(self, db, audit: Audit):
        self.repo = Repo(db, Task)
        self.audit = audit

    def create(self, data: TaskIn, actor: str = "user") -> dict:
        if data.parent_id:
            self.repo.get(data.parent_id)  # parent must exist
        task = self.repo.add(**data.model_dump())
        self.audit.record(actor, "task.create", task.id)
        return to_dict(task)

    def get(self, task_id: str) -> dict:
        return to_dict(self.repo.get(task_id))

    def all(self, status: str | None = None, limit: int = 100) -> list[dict]:
        filters: dict[str, Any] = {"status": status} if status else {}
        return [to_dict(t) for t in self.repo.all(limit=limit, order_by=Task.created_at, **filters)]

    def update(self, task_id: str, data: TaskUpdate, actor: str = "user") -> dict:
        task = self.repo.update(task_id, **data.model_dump(exclude_unset=True))
        self.audit.record(actor, "task.update", task_id)
        return to_dict(task)

    def complete(self, task_id: str, actor: str = "user") -> dict:
        self.audit.record(actor, "task.complete", task_id)
        return to_dict(self.repo.update(task_id, status="done"))

    def reopen(self, task_id: str, actor: str = "user") -> dict:
        self.audit.record(actor, "task.reopen", task_id)
        return to_dict(self.repo.update(task_id, status="open"))

    def delete(self, task_id: str, actor: str = "user") -> None:
        self.repo.delete(task_id)
        self.audit.record(actor, "task.delete", task_id)

    def undelete(self, task_id: str) -> dict:
        return to_dict(self.repo.undelete(task_id))

    def prioritized(self) -> list[dict]:
        """Open tasks: overdue first, then by priority, then by due date."""
        current = now()

        def key(t: Task):
            overdue = t.due is not None and t.due < current
            return (not overdue, PRIORITY_RANK[t.priority], t.due or current.replace(year=9999))

        return [to_dict(t) for t in sorted(self.repo.all(status="open", limit=1000), key=key)]
