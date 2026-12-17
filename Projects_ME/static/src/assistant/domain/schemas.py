"""Input shapes for the API and the agent tools. Unknown fields are refused."""

from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dateutil.rrule import rrulestr
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from assistant.domain.enums import Priority


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TaskIn(Strict):
    title: str = Field(min_length=1, max_length=300)
    notes: str = ""
    priority: Priority = "medium"
    due: AwareDatetime | None = None
    parent_id: str | None = None


class TaskUpdate(Strict):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    notes: str | None = None
    priority: Priority | None = None
    due: AwareDatetime | None = None


def normalize_rule(rule: str | None) -> str:
    """'weekly' -> 'FREQ=WEEKLY'; full rules like 'FREQ=MONTHLY;BYDAY=3TU' are checked and kept."""
    rule = (rule or "").strip().removeprefix("RRULE:")
    if rule.lower() in ("", "none"):
        return ""
    if rule.lower() in ("daily", "weekly", "monthly", "yearly"):
        return f"FREQ={rule.upper()}"
    try:
        rrulestr(rule, dtstart=datetime(2000, 1, 1))
    except (ValueError, TypeError) as exc:
        raise ValueError(f"invalid recurrence rule {rule!r}") from exc
    return rule.upper()


def check_timezone(tz: str | None) -> str | None:
    if tz is not None:
        try:
            ZoneInfo(tz)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"unknown time zone {tz!r}") from exc
    return tz


class EventIn(Strict):
    title: str = Field(min_length=1, max_length=300)
    start: AwareDatetime
    end: AwareDatetime | None = None  # may be left out for all-day events (= one day)
    location: str = ""
    timezone: str | None = None  # default: the user's time zone
    recurrence: str = ""  # none | daily | weekly | monthly | an RRULE like FREQ=WEEKLY;BYDAY=TH
    all_day: bool = False

    @field_validator("recurrence")
    @classmethod
    def _rule(cls, v):
        return normalize_rule(v)

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v):
        return check_timezone(v)

    @model_validator(mode="after")
    def _end_after_start(self):
        if self.end is None and not self.all_day:
            raise ValueError("end is required unless all_day is true")
        if self.end is not None and self.end <= self.start:
            raise ValueError("end must be after start")
        return self


class EventUpdate(Strict):
    title: str | None = None
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None
    location: str | None = None
    timezone: str | None = None
    recurrence: str | None = None

    @field_validator("recurrence")
    @classmethod
    def _rule(cls, v):
        return None if v is None else normalize_rule(v)

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v):
        return check_timezone(v)


class OccurrenceChange(Strict):
    """Move or cancel ONE occurrence of a repeating event."""

    original_start: AwareDatetime
    new_start: AwareDatetime | None = None
    cancel: bool = False

    @model_validator(mode="after")
    def _one_action(self):
        if self.cancel == (self.new_start is not None):
            raise ValueError("give either new_start or cancel=true")
        return self


class NoteIn(Strict):
    title: str = Field(min_length=1, max_length=300)
    body: str = ""
    tags: list[str] = []


class NoteUpdate(Strict):
    title: str | None = None
    body: str | None = None
    tags: list[str] | None = None


class ChatIn(Strict):
    message: str = Field(min_length=1)
    conversation_id: str | None = None
    write_mode: str | None = None

