"""User profile (a JSON file) and long-term memories (facts in the database)."""

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from assistant.core.errors import NotFound
from assistant.database.models import Memory
from assistant.repositories.base import Repo, to_dict


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = ""
    role: str = ""
    work_start: int = 9  # hour
    work_end: int = 17
    tone: str = "friendly"


class ProfileStore:
    def __init__(self, path: Path):
        self.path = path

    def get(self) -> Profile:
        if not self.path.exists():
            return Profile()
        return Profile.model_validate_json(self.path.read_text(encoding="utf-8"))

    def update(self, **changes) -> Profile:
        profile = Profile.model_validate({**self.get().model_dump(), **changes})  # validated before saving
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(profile.model_dump_json(indent=2), encoding="utf-8")
        tmp.replace(self.path)
        return profile


class MemoryService:
    def __init__(self, db):
        self.repo = Repo(db, Memory)

    def remember(self, subject: str, predicate: str, value: str, source: str = "user") -> dict:
        """Same subject+predicate with a new value replaces the old one (kept as 'superseded')."""
        for old in self.repo.all(subject=subject, predicate=predicate, status="active"):
            if old.value == value:
                return to_dict(old)  # already known
            self.repo.update(old.id, status="superseded")
        return to_dict(self.repo.add(subject=subject, predicate=predicate, value=value, source=source))

    def all(self, status: str = "active") -> list[dict]:
        return [to_dict(m) for m in self.repo.all(status=status, limit=500, order_by=Memory.created_at)]

    def forget(self, memory_id: str) -> None:
        if self.repo.get(memory_id).status == "forgotten":
            raise NotFound("memory not found")
        self.repo.update(memory_id, status="forgotten")

    def erase(self, memory_id: str) -> None:
        self.repo.delete(memory_id)

    def as_prompt(self) -> str:
        facts = [f"- {m['subject']} {m['predicate']}: {m['value']}" for m in self.all()]
        return "What you know about the user:\n" + "\n".join(facts) if facts else ""


def profile_prompt(profile: Profile) -> str:
    return "User profile: " + json.dumps(profile.model_dump())
