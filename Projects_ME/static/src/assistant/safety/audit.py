"""Audit log: every change is written down (who, what, which record)."""

from assistant.database.engine import Database
from assistant.database.models import AuditLog
from assistant.repositories.base import Repo, to_dict


class Audit:
    def __init__(self, db: Database):
        self.repo = Repo(db, AuditLog)

    def record(self, actor: str, action: str, target: str = "", **detail) -> None:
        self.repo.add(actor=actor, action=action, target=target, detail=detail)

    def recent(self, limit: int = 100) -> list[dict]:
        return [to_dict(r) for r in self.repo.all(limit=limit, order_by=AuditLog.id.desc())]
