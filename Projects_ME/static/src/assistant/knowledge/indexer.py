"""Index a workspace folder: read each file, split it, store the pieces for search.
Unchanged files (same SHA-256) are skipped; deleted files are removed from the index."""

import hashlib
from datetime import UTC, datetime

from sqlalchemy import delete, select, text

from assistant.database.models import Chunk, Document
from assistant.knowledge.chunking import chunk_text
from assistant.knowledge.extract import SUPPORTED, extract_text
from assistant.security.workspace import resolve


class Indexer:
    def __init__(self, db, workspaces: dict[str, str]):
        self.db = db
        self.workspaces = workspaces

    def index(self, ws: str, folder: str = "") -> dict:
        root = resolve(self.workspaces, ws)
        base = resolve(self.workspaces, ws, folder)
        stats = {"indexed": 0, "unchanged": 0, "skipped": 0, "removed": 0}
        seen = set()
        for path in sorted(base.rglob("*")):
            rel = path.relative_to(root).as_posix()
            if not path.is_file() or any(part.startswith(".") for part in path.relative_to(root).parts):
                continue
            if path.suffix.lower() not in SUPPORTED:
                stats["skipped"] += 1
                continue
            seen.add(rel)
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            with self.db.session() as s:
                doc = s.scalar(select(Document).filter_by(workspace=ws, path=rel))
                if doc and doc.sha256 == sha:
                    stats["unchanged"] += 1
                    continue
            content = extract_text(path)
            if not content or not content.strip():
                stats["skipped"] += 1
                continue
            modified = datetime.fromtimestamp(path.stat().st_mtime, UTC)
            self._store(ws, rel, path.stem, sha, modified, chunk_text(content))
            stats["indexed"] += 1
        stats["removed"] = self._remove_missing(ws, folder, seen)
        return stats

    def _store(self, ws: str, rel: str, title: str, sha: str, modified: datetime, chunks: list[str]) -> None:
        with self.db.session() as s:
            old = s.scalar(select(Document).filter_by(workspace=ws, path=rel))
            if old:
                self._delete_doc(s, old.id)
            doc = Document(workspace=ws, path=rel, title=title, sha256=sha, modified_at=modified)
            s.add(doc)
            s.flush()
            for i, piece in enumerate(chunks):
                chunk = Chunk(document_id=doc.id, seq=i, text=piece)
                s.add(chunk)
                s.flush()
                s.execute(text("INSERT INTO chunk_fts(text, chunk_id) VALUES (:t, :c)"), {"t": piece, "c": chunk.id})

    def _remove_missing(self, ws: str, folder: str, seen: set[str]) -> int:
        removed = 0
        with self.db.session() as s:
            for doc in s.scalars(select(Document).filter_by(workspace=ws)).all():
                if doc.path.startswith(folder) and doc.path not in seen:
                    self._delete_doc(s, doc.id)
                    removed += 1
        return removed

    @staticmethod
    def _delete_doc(s, doc_id: str) -> None:
        s.execute(text("DELETE FROM chunk_fts WHERE chunk_id IN (SELECT id FROM chunks WHERE document_id = :d)"),
                  {"d": doc_id})
        s.execute(delete(Chunk).where(Chunk.document_id == doc_id))
        s.execute(delete(Document).where(Document.id == doc_id))
