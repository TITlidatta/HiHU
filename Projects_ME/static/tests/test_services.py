from datetime import UTC, date, datetime, timedelta

import pytest
from pydantic import ValidationError

from assistant.core.errors import Forbidden, NotFound
from assistant.domain.schemas import EventIn, NoteIn, TaskIn, TaskUpdate


def dt(day, hour, minute=0):
    return datetime(2026, 3, day, hour, minute, tzinfo=UTC)


def test_task_lifecycle(c):
    t = c.tasks.create(TaskIn(title="Write report", priority="high"))
    assert c.tasks.update(t["id"], TaskUpdate(notes="draft first"))["notes"] == "draft first"
    assert c.tasks.complete(t["id"])["status"] == "done"
    assert c.tasks.reopen(t["id"])["status"] == "open"
    c.tasks.delete(t["id"])
    with pytest.raises(NotFound):
        c.tasks.get(t["id"])
    assert c.tasks.undelete(t["id"])["id"] == t["id"]
    assert [a["action"] for a in c.audit.recent()][:2] == ["task.delete", "task.reopen"]


def test_prioritized_puts_overdue_first(c):
    past = datetime.now(UTC) - timedelta(days=1)
    c.tasks.create(TaskIn(title="urgent", priority="urgent"))
    c.tasks.create(TaskIn(title="overdue low", priority="low", due=past))
    c.tasks.create(TaskIn(title="medium"))
    assert [t["title"] for t in c.tasks.prioritized()] == ["overdue low", "urgent", "medium"]


def test_task_needs_aware_datetime():
    with pytest.raises(ValidationError):
        TaskIn(title="x", due=datetime(2026, 3, 1))


def test_weekly_event_repeats_and_clashes(c):
    c.calendar.create(EventIn(title="Standup", start=dt(2, 9), end=dt(2, 9, 30), recurrence="weekly"))
    c.calendar.create(EventIn(title="Review", start=dt(9, 9, 15), end=dt(9, 10)))
    occ = c.calendar.occurrences(dt(1, 0), dt(20, 0))
    assert [o["start"][:10] for o in occ if o["title"] == "Standup"] == ["2026-03-02", "2026-03-09", "2026-03-16"]
    clashes = c.calendar.clashes(dt(9, 0), dt(10, 0))
    assert len(clashes) == 1 and {clashes[0][0]["title"], clashes[0][1]["title"]} == {"Standup", "Review"}


def test_free_slots(c):
    c.calendar.create(EventIn(title="Busy", start=dt(4, 10), end=dt(4, 12)))
    slots = c.calendar.free_slots(date(2026, 3, 4), minutes=30)
    assert [(s["start"][11:16], s["end"][11:16]) for s in slots] == [("09:00", "10:00"), ("12:00", "17:00")]


def test_event_end_must_follow_start():
    with pytest.raises(ValidationError):
        EventIn(title="bad", start=dt(4, 10), end=dt(4, 9))


def test_note_search(c):
    c.notes.create(NoteIn(title="Beacon", body="pilot budget is 40k"))
    c.notes.create(NoteIn(title="Groceries", body="milk"))
    assert [n["title"] for n in c.notes.search("budget")] == ["Beacon"]


def test_files_write_read_delete(c, workspace):
    c.files.write("main", "notes/a.md", "hello")
    assert c.files.read("main", "notes/a.md") == "hello"
    assert c.files.search("main", "a.md") == ["notes/a.md"]
    c.files.delete("main", "notes/a.md")
    assert (workspace / ".trash" / "a.md").exists()
    with pytest.raises(Forbidden):
        c.files.read("main", "../secret.txt")


def test_memory_supersedes_old_value(c):
    old = c.memory.remember("Meera", "lives in", "Pune")
    assert c.memory.remember("Meera", "lives in", "Pune")["id"] == old["id"]  # no duplicate
    c.memory.remember("Meera", "lives in", "Mumbai")
    assert [m["value"] for m in c.memory.all()] == ["Mumbai"]
    assert [m["value"] for m in c.memory.all("superseded")] == ["Pune"]


def test_profile_is_validated(c):
    assert c.profile.update(name="Asha", work_start=8).work_start == 8
    assert c.profile.get().name == "Asha"
    with pytest.raises(ValidationError):
        c.profile.update(unknown_field=1)
