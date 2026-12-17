"""Note rules: CRUD and a simple text search."""

from sqlalchemy import or_, select

from assistant.database.models import Note
from assistant.domain.schemas import NoteIn, NoteUpdate
from assistant.repositories.base import Repo, to_dict
from assistant.safety.audit import Audit


class NoteService:
    def __init__(self, db, audit: Audit):
        self.db = db
        self.repo = Repo(db, Note)
        self.audit = audit

    def create(self, data: NoteIn, actor: str = "user") -> dict:
        note = self.repo.add(**data.model_dump())
        self.audit.record(actor, "note.create", note.id)
        return to_dict(note)

    def get(self, note_id: str) -> dict:
        return to_dict(self.repo.get(note_id))

    def all(self, limit: int = 100) -> list[dict]:
        return [to_dict(n) for n in self.repo.all(limit=limit, order_by=Note.created_at)]

    def update(self, note_id: str, data: NoteUpdate, actor: str = "user") -> dict:
        self.audit.record(actor, "note.update", note_id)
        return to_dict(self.repo.update(note_id, **data.model_dump(exclude_unset=True)))

    def delete(self, note_id: str, actor: str = "user") -> None:
        self.repo.delete(note_id)
        self.audit.record(actor, "note.delete", note_id)

    def search(self, q: str, limit: int = 20) -> list[dict]:
        like = f"%{q}%"
        query = select(Note).where(Note.deleted.is_(False), or_(Note.title.ilike(like), Note.body.ilike(like)))
        with self.db.session() as s:
            return [to_dict(n) for n in s.scalars(query.limit(limit))]
