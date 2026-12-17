from fastapi import APIRouter, Depends
from pydantic import BaseModel

from assistant.api.deps import get_c
from assistant.core.errors import AppError
from assistant.jobs.registry import HANDLERS

router = APIRouter(prefix="/jobs", tags=["jobs"])


class JobIn(BaseModel):
    kind: str
    payload: dict = {}


@router.get("")
def list_jobs(status: str | None = None, c=Depends(get_c)):
    return c.jobs.all(status)


@router.get("/kinds")
def kinds():
    return sorted(HANDLERS)


@router.post("", status_code=202)
def create_job(body: JobIn, c=Depends(get_c)):
    if body.kind not in HANDLERS:
        raise AppError(f"unknown job kind {body.kind!r}", code="unknown_kind")
    return c.jobs.enqueue(body.kind, body.payload)


@router.get("/{job_id}")
def get_job(job_id: str, c=Depends(get_c)):
    return c.jobs.get(job_id)


@router.post("/{job_id}/cancel")
def cancel(job_id: str, c=Depends(get_c)):
    return c.jobs.cancel(job_id)


@router.post("/{job_id}/retry")
def retry(job_id: str, c=Depends(get_c)):
    return c.jobs.retry(job_id)
