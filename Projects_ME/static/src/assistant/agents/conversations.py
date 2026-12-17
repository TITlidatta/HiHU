"""Chat history: user messages and final replies, stored as text."""

from sqlalchemy import delete, select

from assistant.database.models import Conversation, Message
from assistant.repositories.base import Repo, to_dict


class ConversationStore:
    def __init__(self, db, context_messages: int = 30):
        self.db = db
        self.repo = Repo(db, Conversation)
        self.context_messages = context_messages

    def create(self, assistant: str) -> str:
        return self.repo.add(assistant=assistant).id

    def ensure(self, conversation_id: str) -> None:
        self.repo.get(conversation_id)

    def all(self) -> list[dict]:
        return [to_dict(c) for c in self.repo.all(order_by=Conversation.created_at.desc())]

    def messages(self, conversation_id: str) -> list[dict]:
        self.ensure(conversation_id)
        with self.db.session() as s:
            rows = s.scalars(select(Message).filter_by(conversation_id=conversation_id).order_by(Message.id))
            return [to_dict(m) for m in rows]

    def history(self, conversation_id: str) -> list[dict]:
        """The last N messages in model format."""
        recent = self.messages(conversation_id)[-self.context_messages:]
        return [{"role": m["role"], "content": m["content"]} for m in recent]

    def append(self, conversation_id: str, role: str, content: str, meta: dict | None = None) -> None:
        with self.db.session() as s:
            s.add(Message(conversation_id=conversation_id, role=role, content=content, meta=meta or {}))

    def delete(self, conversation_id: str) -> None:
        self.ensure(conversation_id)
        with self.db.session() as s:
            s.execute(delete(Message).where(Message.conversation_id == conversation_id))
            s.execute(delete(Conversation).where(Conversation.id == conversation_id))
