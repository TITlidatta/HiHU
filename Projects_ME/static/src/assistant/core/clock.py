"""Time helpers. Everything is stored in UTC."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo


def now() -> datetime:
    return datetime.now(UTC)


def local_now(tz: str) -> datetime:
    return now().astimezone(ZoneInfo(tz))


def to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        raise ValueError("datetime must include a UTC offset")
    return dt.astimezone(UTC)
