"""Background job queue stored in SQLite. Jobs survive restarts.
Life of a job: queued -> running -> done | failed (retried up to max_attempts) | cancelled."""

from typing import Any

from sqlalchemy import select, update

from assistant.core.errors import Conflict
from assistant.database.models import Job
from assistant.repositories.base import Repo, to_dict


class JobQueue:
    def __init__(self, db):
        self.db = db
        self.repo = Repo(db, Job)

    def enqueue(self, kind: str, payload: dict | None = None, max_attempts: int = 3) -> dict:
        return to_dict(self.repo.add(kind=kind, payload=payload or {}, max_attempts=max_attempts))

    def get(self, job_id: str) -> dict:
        return to_dict(self.repo.get(job_id))

    def all(self, status: str | None = None, limit: int = 100) -> list[dict]:
        filters: dict[str, Any] = {"status": status} if status else {}
        return [to_dict(j) for j in self.repo.all(limit=limit, order_by=Job.created_at.desc(), **filters)]

    def claim_next(self) -> Job | None:
        """Take the oldest queued job. The status check in the UPDATE makes sure two workers
        never take the same job."""
        with self.db.session() as s:
            job = s.scalar(select(Job).filter_by(status="queued").order_by(Job.created_at).limit(1))
            if job is None:
                return None
            taken = s.execute(update(Job).where(Job.id == job.id, Job.status == "queued")
                              .values(status="running", attempts=Job.attempts + 1)).rowcount
            if not taken:
                return None
        return self.repo.get(job.id)

    def finish(self, job_id: str, result) -> None:
        self.repo.update(job_id, status="done", result=result, error="")

    def fail(self, job_id: str, error: str) -> None:
        job = self.repo.get(job_id)
        status = "queued" if job.attempts < job.max_attempts else "failed"
        self.repo.update(job_id, status=status, error=error)

    def cancel(self, job_id: str) -> dict:
        if self.repo.get(job_id).status in ("done", "failed", "cancelled"):
            raise Conflict("job already finished")
        return to_dict(self.repo.update(job_id, status="cancelled"))

    def retry(self, job_id: str) -> dict:
        if self.repo.get(job_id).status not in ("failed", "cancelled"):
            raise Conflict("only failed or cancelled jobs can be retried")
        return to_dict(self.repo.update(job_id, status="queued", attempts=0, error=""))

    def recover(self) -> int:
        """After a crash, jobs left 'running' go back to the queue."""
        with self.db.session() as s:
            return s.execute(update(Job).where(Job.status == "running").values(status="queued")).rowcount
