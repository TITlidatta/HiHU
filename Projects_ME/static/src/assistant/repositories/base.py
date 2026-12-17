"""Generic data access: get / list / add / update / delete for any table."""

from datetime import datetime
from typing import Any

from sqlalchemy import select

from assistant.core.errors import NotFound
from assistant.database.engine import Database


def to_dict(obj: Any) -> dict[str, Any]:
    """Turn a table row into plain JSON-friendly data."""
    out = {}
    for col in obj.__table__.columns:
        value = getattr(obj, col.name)
        out[col.name] = value.isoformat() if isinstance(value, datetime) else value
    return out


class Repo:
    def __init__(self, db: Database, model: type):
        self.db = db
        self.model = model
        self.soft = hasattr(model, "deleted")  # soft delete if the table has a "deleted" column

    def get(self, id: Any, include_deleted: bool = False):
        with self.db.session() as s:
            row = s.get(self.model, id)
            if row is None or (self.soft and row.deleted and not include_deleted):
                raise NotFound(f"{self.model.__name__} {id} not found")
            return row

    def all(self, limit: int = 100, order_by: Any = None, **filters: Any) -> list:
        query: Any = select(self.model).filter_by(**filters)
        if self.soft and "deleted" not in filters:
            query = query.filter_by(deleted=False)
        if order_by is not None:
            query = query.order_by(order_by)
        with self.db.session() as s:
            return list(s.scalars(query.limit(limit)))

    def add(self, **fields: Any):
        with self.db.session() as s:
            row = self.model(**fields)
            s.add(row)
            s.flush()
            return row

    def update(self, id: Any, **fields: Any):
        with self.db.session() as s:
            row = s.get(self.model, id)
            if row is None or (self.soft and row.deleted):
                raise NotFound(f"{self.model.__name__} {id} not found")
            for key, value in fields.items():
                setattr(row, key, value)
            s.flush()
            return row

    def delete(self, id: Any) -> None:
        if self.soft:
            self.update(id, deleted=True)
            return
        with self.db.session() as s:
            row = s.get(self.model, id)
            if row is None:
                raise NotFound(f"{self.model.__name__} {id} not found")
            s.delete(row)

    def undelete(self, id: Any):
        with self.db.session() as s:
            row = s.get(self.model, id)
            if row is None:
                raise NotFound(f"{self.model.__name__} {id} not found")
            row.deleted = False
            return row
