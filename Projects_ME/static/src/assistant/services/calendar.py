"""Calendar rules: events, repeating events, one-off changes, clashes and free time.

How repeats work: a rule like FREQ=WEEKLY;BYDAY=TH is applied to the event's LOCAL wall-clock
time in its own time zone, then each occurrence is converted to UTC. So a 10:00 London meeting
stays at 10:00 London time when the UK clocks change (and moves from 15:30 to 14:30 IST).
"""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from dateutil.rrule import rrulestr

from assistant.core.errors import NotFound
from assistant.database.models import Event
from assistant.domain.schemas import EventIn, EventUpdate, OccurrenceChange
from assistant.repositories.base import Repo, to_dict
from assistant.safety.audit import Audit


def _key(dt: datetime) -> str:
    """Exceptions are matched by start time in UTC."""
    return dt.astimezone(UTC).isoformat()


class CalendarService:
    def __init__(self, db, audit: Audit, timezone: str = "UTC"):
        self.repo = Repo(db, Event)
        self.audit = audit
        self.default_tz = timezone
        self.tz = ZoneInfo(timezone)

    def create(self, data: EventIn, actor: str = "user") -> dict:
        fields = data.model_dump()
        fields["timezone"] = data.timezone or self.default_tz
        if data.all_day:  # whole local days: midnight to midnight
            tz = ZoneInfo(fields["timezone"])
            first = data.start.astimezone(tz).date()
            last = data.end.astimezone(tz).date() if data.end else first + timedelta(days=1)
            fields["start"] = datetime.combine(first, time(0), tz)
            fields["end"] = datetime.combine(max(last, first + timedelta(days=1)), time(0), tz)
        event = self.repo.add(**fields)
        self.audit.record(actor, "event.create", event.id)
        return to_dict(event)

    def get(self, event_id: str) -> dict:
        return to_dict(self.repo.get(event_id))

    def all(self, limit: int = 200) -> list[dict]:
        return [to_dict(e) for e in self.repo.all(limit=limit, order_by=Event.start)]

    def update(self, event_id: str, data: EventUpdate, actor: str = "user") -> dict:
        fields = data.model_dump(exclude_unset=True)
        current = self.repo.get(event_id)
        if fields.get("end", current.end) <= fields.get("start", current.start):
            raise ValueError("end must be after start")
        self.audit.record(actor, "event.update", event_id)
        return to_dict(self.repo.update(event_id, **fields))

    def delete(self, event_id: str, actor: str = "user") -> None:
        self.repo.delete(event_id)
        self.audit.record(actor, "event.delete", event_id)

    def change_occurrence(self, event_id: str, change: OccurrenceChange, actor: str = "user") -> dict:
        """Move or cancel one occurrence; the rest of the series stays as it is."""
        event = self.repo.get(event_id)
        original = _key(change.original_start)
        if original not in {_key(s) for s in self._starts(event, change.original_start - timedelta(seconds=1),
                                                            change.original_start + timedelta(seconds=1))}:
            raise NotFound("this event has no occurrence at that time")
        kept = [x for x in event.exceptions if x["original_start"] != original]
        new_start = _key(change.new_start) if change.new_start else None  # None = cancelled
        self.audit.record(actor, "event.occurrence", event_id, original=original, new_start=new_start)
        return to_dict(self.repo.update(event_id, exceptions=[*kept, {"original_start": original,
                                                                       "new_start": new_start}]))

    def _starts(self, e: Event, start: datetime, end: datetime) -> list[datetime]:
        """Start times (UTC) of the series that may touch [start, end), before exceptions."""
        if not e.recurrence:
            return [e.start]
        tz = ZoneInfo(e.timezone)
        local_first = e.start.astimezone(tz).replace(tzinfo=None)  # wall-clock time
        rule = rrulestr(e.recurrence, dtstart=local_first)
        length = e.end - e.start
        window_from = (start - length).astimezone(tz).replace(tzinfo=None)
        window_to = end.astimezone(tz).replace(tzinfo=None)
        return [s.replace(tzinfo=tz).astimezone(UTC) for s in rule.between(window_from, window_to, inc=True)]

    def occurrences(self, start: datetime, end: datetime) -> list[dict]:
        """Every event happening between start and end: repeats expanded, one-off moves applied."""
        out = []
        for e in self.repo.all(limit=10_000):
            length = e.end - e.start
            changes = {x["original_start"]: x["new_start"] for x in e.exceptions}
            starts = [s for s in self._starts(e, start, end) if _key(s) not in changes]
            starts += [datetime.fromisoformat(new) for new in changes.values() if new]  # moved ones
            for s in starts:
                if s < end and s + length > start:
                    out.append({"event_id": e.id, "title": e.title, "all_day": e.all_day,
                                "start": _key(s), "end": _key(s + length)})
        return sorted(out, key=lambda o: o["start"])

    def clashes(self, start: datetime, end: datetime) -> list[tuple[dict, dict]]:
        """Pairs of timed occurrences that overlap (all-day items like holidays are not clashes)."""
        items = [o for o in self.occurrences(start, end) if not o["all_day"]]
        return [(a, b) for i, a in enumerate(items) for b in items[i + 1:] if b["start"] < a["end"]]

    def free_slots(self, day: date, minutes: int = 30, work_start: int = 9, work_end: int = 17) -> list[dict]:
        """Free gaps of at least `minutes` inside working hours on one day (all-day events block the day)."""
        cursor = datetime.combine(day, time(work_start), self.tz)
        day_end = datetime.combine(day, time(work_end), self.tz)
        slots = []
        for occ in self.occurrences(cursor, day_end):
            # show every time in the user's zone, not UTC
            busy_start = datetime.fromisoformat(occ["start"]).astimezone(self.tz)
            busy_end = datetime.fromisoformat(occ["end"]).astimezone(self.tz)
            if busy_start - cursor >= timedelta(minutes=minutes):
                slots.append({"start": cursor.isoformat(), "end": busy_start.isoformat()})
            cursor = max(cursor, busy_end)
        if day_end - cursor >= timedelta(minutes=minutes):
            slots.append({"start": cursor.isoformat(), "end": day_end.isoformat()})
        return slots
