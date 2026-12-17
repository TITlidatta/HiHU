"""Meeting analysis, email drafts and presentations. Each runs as a background job (202)."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from assistant.api.deps import get_c
from assistant.graphs.common import list_artifacts

router = APIRouter(tags=["meetings, emails, presentations"])


class MeetingIn(BaseModel):
    transcript: str
    title: str = "Meeting"


class EmailIn(BaseModel):
    email: str
    instructions: str = ""


class PresentationIn(BaseModel):
    topic: str
    slides: int = 5
    notes: str = ""


@router.post("/meetings/analyze", status_code=202)
def analyze(body: MeetingIn, c=Depends(get_c)):
    return c.jobs.enqueue("meeting.analyze", body.model_dump())


@router.post("/emails/draft", status_code=202)
def draft(body: EmailIn, c=Depends(get_c)):
    return c.jobs.enqueue("email.draft", body.model_dump())


@router.post("/presentations", status_code=202)
def presentation(body: PresentationIn, c=Depends(get_c)):
    return c.jobs.enqueue("presentation.create", body.model_dump())


@router.get("/artifacts")
def artifacts(kind: str | None = None, c=Depends(get_c)):
    return list_artifacts(c, kind)
