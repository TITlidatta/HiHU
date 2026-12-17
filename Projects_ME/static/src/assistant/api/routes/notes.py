from fastapi import APIRouter, Depends

from assistant.api.deps import get_c
from assistant.domain.schemas import NoteIn, NoteUpdate

router = APIRouter(prefix="/notes", tags=["notes"])


@router.get("")
def list_notes(c=Depends(get_c)):
    return c.notes.all()


@router.post("", status_code=201)
def create_note(body: NoteIn, c=Depends(get_c)):
    return c.notes.create(body)


@router.get("/search")
def search(q: str, c=Depends(get_c)):
    return c.notes.search(q)


@router.get("/{note_id}")
def get_note(note_id: str, c=Depends(get_c)):
    return c.notes.get(note_id)


@router.patch("/{note_id}")
def update_note(note_id: str, body: NoteUpdate, c=Depends(get_c)):
    return c.notes.update(note_id, body)


@router.delete("/{note_id}", status_code=204)
def delete_note(note_id: str, c=Depends(get_c)):
    c.notes.delete(note_id)
