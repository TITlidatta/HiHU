"""Shared helper for the meeting / email / presentation features."""

from typing import Any

from assistant.database.models import Artifact
from assistant.repositories.base import Repo, to_dict


def save_artifact(c, kind: str, title: str, content: dict) -> dict:
    return to_dict(Repo(c.db, Artifact).add(kind=kind, title=title, content=content))


def list_artifacts(c, kind: str | None = None) -> list[dict]:
    filters: dict[str, Any] = {"kind": kind} if kind else {}
    return [to_dict(a) for a in Repo(c.db, Artifact).all(order_by=Artifact.created_at.desc(), **filters)]
