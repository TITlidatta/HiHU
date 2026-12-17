# Calendar: time zones, recurrence and clashes

## Storage
- Start and end are stored in **UTC**, plus the event's IANA zone (`timezone`). Naive times are rejected.
- `end_timezone` is optional, for events that end in another zone. Example: a flight that departs Mumbai and lands in London.
- All-day events store `start_date` and `end_date` (inclusive). They are not instants.

## Recurrence rules
- A recurring event (RFC 5545 `RRULE`) repeats in **its own zone's wall-clock time**.
  - A weekly 10:00 Europe/London meeting stays at 10:00 London time.
  - Seen from Asia/Kolkata, it moves from 15:30 to 14:30 IST when UK clocks go forward on 29 March 2026.
  - The UI shows `start_local` in the viewer's zone, so the move is visible.
- **DST gap.** A local time that does not exist, such as 01:30 on spring-forward night, is shifted forward by the gap and flagged `shifted_for_dst_gap: true`.
- **Ambiguous time.** At autumn fall-back, the first instance is used (`fold=0`).
- **Duration** is kept in absolute time. A 45-minute meeting is 45 minutes on clock-change days too.
- **All-day events** cover whole local days in the event's zone.
- **Exceptions** are keyed by an occurrence's *original* UTC start, so they survive later edits to other occurrences.
  - `POST /v1/events/{id}/occurrence` with `{"original_start": ..., "cancel": true}` cancels one occurrence.
  - The same call with `{"original_start": ..., "start": ..., "end": ...}` moves one occurrence. The rest of the series is unchanged.
  - An `original_start` that is not an occurrence of the series is rejected (422). This prevents silently "moving" a date the series does not have.
- Expansion is capped at 2,000 occurrences per query. Allowed frequencies are yearly to hourly; `UNTIL` and `COUNT` are honoured.

## Clashes
- `GET /v1/events/clashes?start&end` expands every series in the window and finds overlaps with a sweep line.
- An event that ends exactly when another starts does **not** clash.
- All-day events are excluded unless `include_all_day=true`, because a birthday rarely blocks a meeting.
- Creating or moving an event returns clash **warnings**; it does not refuse the change.

## ICS import
- `POST /v1/events/import/ics` with a `text/calendar` body.
- Supported: VEVENT with DTSTART/DTEND (UTC, `TZID=`, floating, or `VALUE=DATE`), RRULE, EXDATE, SUMMARY, DESCRIPTION, LOCATION, UID.
- Floating times use the configured `timezone`.
- Import is **idempotent per UID** (`dedup_key = ics:<UID>`). Re-importing the same export creates nothing new.
- EXDATEs become cancelled occurrences.
- Malformed events are listed in the response's `errors`. The rest still import.
