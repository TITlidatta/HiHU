"""Search indexed documents with SQLite full-text search (BM25 ranking).
Each hit also says if its document is an outdated version, and if its text tries to
give instructions to an AI (a possible prompt injection)."""

import re

from sqlalchemy import select, text

from assistant.database.models import Chunk, Document
from assistant.knowledge.injection import looks_like_injection
from assistant.knowledge.versions import current_version_of, version_groups
from assistant.repositories.base import to_dict


def _fts_query(q: str) -> str:
    """Turn free text into a safe FTS query: words joined with OR."""
    words = re.findall(r"\w+", q.lower())
    return " OR ".join(f'"{w}"' for w in words)


class Retriever:
    def __init__(self, db):
        self.db = db

    def search(self, q: str, k: int = 5, workspace: str | None = None) -> list[dict]:
        query = _fts_query(q)
        if not query:
            return []
        sql = text("""
            SELECT c.id, c.seq, c.text, d.id AS doc_id, d.path, d.title, d.workspace, bm25(chunk_fts) AS score
            FROM chunk_fts JOIN chunks c ON c.id = chunk_fts.chunk_id JOIN documents d ON d.id = c.document_id
            WHERE chunk_fts MATCH :q AND (:ws IS NULL OR d.workspace = :ws)
            ORDER BY score LIMIT :k""")
        with self.db.session() as s:
            rows = s.execute(sql, {"q": query, "ws": workspace, "k": k}).mappings().all()
        newer = current_version_of(self.documents())
        return [{"source": f"S{i}", "document_id": r["doc_id"], "path": r["path"], "title": r["title"],
                 "chunk": r["seq"], "text": r["text"], "score": round(-r["score"], 4),
                 "outdated": r["path"] in newer, "current_version": newer.get(r["path"]),
                 "flagged": bool(looks_like_injection(r["text"]))}
                for i, r in enumerate(rows, start=1)]

    def versions(self) -> list[dict]:
        return version_groups(self.documents())

    def documents(self) -> list[dict]:
        with self.db.session() as s:
            return [to_dict(d) for d in s.scalars(select(Document).order_by(Document.path))]

    def read(self, document_id: str) -> str:
        with self.db.session() as s:
            chunks = s.scalars(select(Chunk.text).filter_by(document_id=document_id).order_by(Chunk.seq)).all()
        return "\n\n".join(chunks)
