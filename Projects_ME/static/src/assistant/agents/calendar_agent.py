"""Calendar assistant: free time, clashes, create and change events."""

from datetime import date

from pydantic import AwareDatetime

from assistant.agents.base import AgentDef
from assistant.agents.common import RangeArgs, list_events, search
from assistant.agents.tools import ToolArgs, tool
from assistant.domain.schemas import EventIn, EventUpdate, OccurrenceChange


class FreeSlotArgs(ToolArgs):
    day: date
    minutes: int = 30


class UpdateEventArgs(EventUpdate):
    id: str


class CancelOccurrenceArgs(ToolArgs):
    id: str
    original_start: AwareDatetime


class MoveOccurrenceArgs(CancelOccurrenceArgs):
    new_start: AwareDatetime


@tool(FreeSlotArgs)
def find_free_slots(ctx, args):
    """Free time on one day inside the user's working hours."""
    profile = ctx.c.profile.get()
    return ctx.c.calendar.free_slots(args.day, args.minutes, profile.work_start, profile.work_end)


@tool(RangeArgs)
def find_clashes(ctx, args):
    """Pairs of overlapping events between start and end."""
    return ctx.c.calendar.clashes(args.start, args.end)


@tool(EventIn, risk="low")
def create_event(ctx, args):
    """Create a calendar event. recurrence: none, daily, weekly, monthly or an RRULE such as
    FREQ=MONTHLY;BYDAY=3TU. timezone defaults to the user's zone. all_day=true for whole days."""
    return ctx.c.calendar.create(args, actor=ctx.actor)


@tool(UpdateEventArgs, risk="high")
def update_event(ctx, args):
    """Change an existing event (time, title, location, recurrence)."""
    changes = EventUpdate(**args.model_dump(exclude={"id"}, exclude_unset=True))
    return ctx.c.calendar.update(args.id, changes, actor=ctx.actor)


@tool(MoveOccurrenceArgs, risk="high")
def move_occurrence(ctx, args):
    """Move ONE occurrence of a repeating event; the rest of the series is unchanged."""
    change = OccurrenceChange(original_start=args.original_start, new_start=args.new_start)
    return ctx.c.calendar.change_occurrence(args.id, change, actor=ctx.actor)


@tool(CancelOccurrenceArgs, risk="high")
def cancel_occurrence(ctx, args):
    """Cancel ONE occurrence of a repeating event; the rest of the series is unchanged."""
    change = OccurrenceChange(original_start=args.original_start, cancel=True)
    return ctx.c.calendar.change_occurrence(args.id, change, actor=ctx.actor)


def _context(c) -> str:
    p = c.profile.get()
    return f"The user's working hours are {p.work_start}:00-{p.work_end}:00."


AGENT = AgentDef(
    name="calendar", title="Calendar", description="Free slots, clashes, create and update events.",
    instructions="You manage the user's calendar. Check for clashes before creating events. Never offer past times.",
    tools=[list_events, find_free_slots, find_clashes, create_event, update_event, move_occurrence,
           cancel_occurrence, search],
    context=_context,
)
