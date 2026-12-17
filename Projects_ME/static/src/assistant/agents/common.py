"""Read-only tools shared by several assistants."""

from datetime import date

from pydantic import AwareDatetime

from assistant.agents.tools import NoArgs, ToolArgs, tool
from assistant.services.briefing import briefing


class SearchArgs(ToolArgs):
    query: str


class DayArgs(ToolArgs):
    day: date


class RangeArgs(ToolArgs):
    start: AwareDatetime
    end: AwareDatetime


class IdArgs(ToolArgs):
    id: str


@tool(SearchArgs)
def search(ctx, args):
    """Search tasks, notes and events by text."""
    q = args.query.lower()
    return {
        "tasks": [t for t in ctx.c.tasks.all(limit=500) if q in t["title"].lower()][:20],
        "notes": ctx.c.notes.search(args.query),
        "events": [e for e in ctx.c.calendar.all(limit=500) if q in e["title"].lower()][:20],
    }


@tool(DayArgs)
def get_briefing(ctx, args):
    """Events and due tasks for one day."""
    return briefing(ctx.c.calendar, ctx.c.tasks, args.day, ctx.c.settings.timezone)


@tool(NoArgs)
def list_tasks(ctx, args):
    """List open tasks, most important first."""
    return ctx.c.tasks.prioritized()


@tool(RangeArgs)
def list_events(ctx, args):
    """List calendar events between start and end (repeats expanded)."""
    return ctx.c.calendar.occurrences(args.start, args.end)


@tool(IdArgs)
def get_note(ctx, args):
    """Read one note by id."""
    return ctx.c.notes.get(args.id)


READ_TOOLS = [search, get_briefing, list_tasks, list_events, get_note]
