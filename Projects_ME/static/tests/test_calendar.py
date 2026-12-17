"""Repeating events, time zones, all-day events and one-off changes (cases from seed_data/calendar)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from assistant.core.errors import NotFound
from assistant.domain.schemas import EventIn, OccurrenceChange

IST, LONDON = ZoneInfo("Asia/Kolkata"), ZoneInfo("Europe/London")


def at(tz, y, m, d, h=0, mi=0):
    return datetime(y, m, d, h, mi, tzinfo=tz)


def ist_times(c, start, end, title):
    return [datetime.fromisoformat(o["start"]).astimezone(IST).strftime("%m-%d %H:%M")
            for o in c.calendar.occurrences(start, end) if o["title"] == title]


def test_monthly_third_tuesday(c):
    c.calendar.create(EventIn(title="SteerCo", start=at(IST, 2026, 3, 17, 15), end=at(IST, 2026, 3, 17, 16),
                              timezone="Asia/Kolkata", recurrence="FREQ=MONTHLY;BYDAY=3TU"))
    got = ist_times(c, at(IST, 2026, 3, 1), at(IST, 2026, 6, 30), "SteerCo")
    assert got == ["03-17 15:00", "04-21 15:00", "05-19 15:00", "06-16 15:00"]


def test_london_meeting_follows_uk_clock_change(c):
    c.calendar.create(EventIn(title="Beacon sync", start=at(LONDON, 2026, 1, 15, 10),
                              end=at(LONDON, 2026, 1, 15, 10, 45), timezone="Europe/London",
                              recurrence="FREQ=WEEKLY;BYDAY=TH"))
    got = ist_times(c, at(IST, 2026, 3, 19), at(IST, 2026, 4, 3), "Beacon sync")
    assert got == ["03-19 15:30", "03-26 15:30", "04-02 14:30"]  # UK clocks go forward on 29 March


def test_weekday_standup_with_one_cancelled_day(c):
    ev = c.calendar.create(EventIn(title="Standup", start=at(IST, 2026, 3, 2, 9, 45), end=at(IST, 2026, 3, 2, 10),
                                   recurrence="FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR"))
    c.calendar.change_occurrence(ev["id"], OccurrenceChange(original_start=at(IST, 2026, 3, 4, 9, 45), cancel=True))
    days = [t[:5] for t in ist_times(c, at(IST, 2026, 3, 2), at(IST, 2026, 3, 9), "Standup")]
    assert days == ["03-02", "03-03", "03-05", "03-06"]  # no weekend, no 4 March


def test_move_one_occurrence_only(c):
    ev = c.calendar.create(EventIn(title="Sync", start=at(LONDON, 2026, 3, 5, 10), end=at(LONDON, 2026, 3, 5, 10, 45),
                                   timezone="Europe/London", recurrence="weekly"))
    c.calendar.change_occurrence(ev["id"], OccurrenceChange(original_start=at(LONDON, 2026, 3, 12, 10),
                                                            new_start=at(LONDON, 2026, 3, 13, 11)))
    got = ist_times(c, at(IST, 2026, 3, 1), at(IST, 2026, 3, 20), "Sync")
    assert got == ["03-05 15:30", "03-13 16:30", "03-19 15:30"]


def test_changing_a_missing_occurrence_is_refused(c):
    ev = c.calendar.create(EventIn(title="Sync", start=at(IST, 2026, 3, 5, 10), end=at(IST, 2026, 3, 5, 11),
                                   recurrence="weekly"))
    with pytest.raises(NotFound):
        c.calendar.change_occurrence(ev["id"], OccurrenceChange(original_start=at(IST, 2026, 3, 6, 10), cancel=True))


def test_all_day_event_blocks_the_day_but_is_not_a_clash(c):
    c.settings.timezone = "Asia/Kolkata"
    holi = c.calendar.create(EventIn(title="Holi", start=at(IST, 2026, 3, 4), all_day=True, timezone="Asia/Kolkata"))
    assert holi["all_day"]  # midnight to midnight IST:
    assert datetime.fromisoformat(holi["start"]) == at(IST, 2026, 3, 4)
    assert datetime.fromisoformat(holi["end"]) == at(IST, 2026, 3, 5)
    c.calendar.create(EventIn(title="Call", start=at(IST, 2026, 3, 4, 11), end=at(IST, 2026, 3, 4, 12)))
    assert c.calendar.clashes(at(IST, 2026, 3, 4), at(IST, 2026, 3, 5)) == []
    assert c.calendar.free_slots(date(2026, 3, 4)) == []


def test_bad_rule_and_zone_are_rejected():
    for bad in [{"recurrence": "FREQ=SOMETIMES"}, {"timezone": "Mars/Olympus"}]:
        with pytest.raises(ValidationError):
            EventIn(title="x", start=at(IST, 2026, 3, 4, 10), end=at(IST, 2026, 3, 4, 11), **bad)
    with pytest.raises(ValidationError):
        EventIn(title="x", start=at(IST, 2026, 3, 4, 10))  # timed event needs an end


def test_occurrence_endpoint(client):
    ev = client.post("/v1/events", json={"title": "Standup", "start": "2026-03-02T09:45:00+05:30",
                                         "end": "2026-03-02T10:00:00+05:30", "recurrence": "daily"}).json()
    r = client.post(f"/v1/events/{ev['id']}/occurrence",
                    json={"original_start": "2026-03-03T09:45:00+05:30", "cancel": True})
    assert r.status_code == 200 and r.json()["exceptions"][0]["new_start"] is None
