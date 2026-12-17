"""Daily briefing: today's events plus open tasks that are due soon or overdue."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo


def briefing(calendar, tasks, day: date, timezone: str = "UTC") -> dict:
    start = datetime.combine(day, time(0), ZoneInfo(timezone))
    end = start + timedelta(days=1)
    due_soon = [t for t in tasks.prioritized() if t["due"] and datetime.fromisoformat(t["due"]) < end]
    return {"day": day.isoformat(), "events": calendar.occurrences(start, end), "tasks_due": due_soon}
