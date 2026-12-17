from datetime import date

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime

from assistant.api.deps import get_c
from assistant.domain.schemas import EventIn, EventUpdate, OccurrenceChange

router = APIRouter(prefix="/events", tags=["calendar"])


@router.get("")
def list_events(c=Depends(get_c)):
    return c.calendar.all()


@router.post("", status_code=201)
def create_event(body: EventIn, c=Depends(get_c)):
    return c.calendar.create(body)


@router.get("/occurrences")
def occurrences(start: AwareDatetime, end: AwareDatetime, c=Depends(get_c)):
    return c.calendar.occurrences(start, end)


@router.get("/clashes")
def clashes(start: AwareDatetime, end: AwareDatetime, c=Depends(get_c)):
    return c.calendar.clashes(start, end)


@router.get("/free-slots")
def free_slots(day: date, minutes: int = 30, c=Depends(get_c)):
    p = c.profile.get()
    return c.calendar.free_slots(day, minutes, p.work_start, p.work_end)


@router.get("/{event_id}")
def get_event(event_id: str, c=Depends(get_c)):
    return c.calendar.get(event_id)


@router.patch("/{event_id}")
def update_event(event_id: str, body: EventUpdate, c=Depends(get_c)):
    return c.calendar.update(event_id, body)


@router.post("/{event_id}/occurrence")
def change_occurrence(event_id: str, body: OccurrenceChange, c=Depends(get_c)):
    """Move or cancel one occurrence of a repeating event."""
    return c.calendar.change_occurrence(event_id, body)


@router.delete("/{event_id}", status_code=204)
def delete_event(event_id: str, c=Depends(get_c)):
    c.calendar.delete(event_id)
