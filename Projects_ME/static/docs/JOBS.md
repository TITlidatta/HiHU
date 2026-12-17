# Background work: jobs, schedules, streaming, uploads, cache

All of this runs inside the local server process (`lda serve`), or in `lda worker` without the API. Everything is stored in SQLite; there is no Redis, Celery or broker.

## Job queue (`jobs` table)
| State | Meaning |
|---|---|
| `pending` | waiting for `run_at` and a free worker |
| `running` | claimed by a worker that holds a lease (`lease_until`) |
| `failed` | an attempt failed; it will be retried at `run_at` (backoff) |
| `completed` | done; `result` holds the handler's output |
| `dead` | dead-letter: retries used up, or a permanent error. `POST /v1/jobs/{id}/retry` requeues it |
| `cancelled` | the user cancelled it |

**Claiming and priority**
- Jobs are claimed in a `BEGIN IMMEDIATE` transaction, so a job is never claimed twice. This is tested with 6 threads competing for 40 jobs.
- Priority runs from 0 (most urgent) to 9; ties run in `run_at` order.

**Leases and recovery**
- A running job's lease is renewed by a heartbeat (`jobs.heartbeat_seconds`).
- If the process dies, the lease stops being renewed. Once it expires, the job is claimable again, and the lost attempt counts.
- At start-up, jobs left `running` by an earlier process are requeued at once. This is safe because only one server can hold the data directory's lock (`server.lock`, released by the OS even after a crash).
- Tested with a real process killed by `os._exit` mid-job.

**Fencing**
- A worker can complete or fail a job only while it still owns it.
- A worker that wakes up after its lease was taken over cannot overwrite the new owner's result.

**Retries**
- Exponential backoff with "equal jitter": `base·2^(n-1)`, capped at `jobs.backoff_max_seconds`, half fixed and half random.
- `PermanentError` (or any non-retryable error) goes straight to `dead`.
- Per-attempt time limit: `jobs.job_timeout_seconds`, or the handler's own timeout.
- Error text stored on the job is scrubbed of secrets and personal data.

**Cancel**
- A pending job is cancelled immediately.
- A running job is asked to stop. Its heartbeat sees the request: async handlers are cancelled; sync handlers stop at their next `ctx.progress()` or `ctx.check_cancelled()`.

**Dedup**
- `dedup_key` is unique.
- `POST /v1/jobs` with an `Idempotency-Key` never creates two jobs.

**Handlers**
- Registered per kind in the `JobRegistry`. They must tolerate running more than once: use `ctx.dedup_key()` for service creates.
- Only kinds marked `user_enqueuable` can be created through the API.
- Jobs of unknown kinds (for example, a plugin not loaded yet) wait instead of failing.

**Observability**
- Every attempt is one observability run (correlation id = job id).
- `GET /v1/jobs/stats` shows queue depth, the age of the oldest runnable job, work-limiter use and cache hit rate.

## Schedules (`schedules` table)
- **Timing**: an RFC 5545 `rrule` (evaluated in the schedule's own zone, with calendar DST rules), `interval_seconds` (minimum 10), or one-off (`start_at` only).
- **Missed runs** apply when the app was off or the laptop asleep. An occurrence later than `jobs.missed_grace_seconds` (default 5 minutes) is *missed*.

| Policy | Behaviour | Used by |
|---|---|---|
| `run_late` | run each missed occurrence (newest `max_catchup` kept), flagged `late` | reminders |
| `run_once` | coalesce into one run with `coalesced: N` | daily briefing, maintenance |
| `skip` | drop them; wait for the next occurrence | polling-style work |

- Every decision is written to the feed as a `schedule.missed` event.
- **Pausing** (`enabled=false`): time spent paused is not "missed". Resuming continues from the next future occurrence.
- **Crash safety**: advancing a schedule and inserting its jobs happen in one transaction. Job dedup keys are `sched:<id>:<occurrence>`, so a repeated tick cannot double-run.
- **Built-in schedules**:
  - `builtin:daily-briefing` follows `jobs.daily_briefing_time` and `timezone`, updated live.
  - `builtin:maintenance` runs nightly: retention, expired uploads, expired cache.
  - They can be paused but not deleted.
- **Reminders**: `POST /v1/reminders {at, message, task_id?, event_id?}` creates a one-off `run_late` schedule. When it fires, a `reminder` notification goes on the feed, marked `late` if the machine was asleep.

## Work limiter
- Two independent pools: **interactive** (`jobs.interactive_max_concurrency`) and **background** (`jobs.background_max_concurrency`).
- Background jobs can fill only their own pool, so a burst of indexing never delays a chat reply.
- Limits are read on every acquire, so changes take effect immediately.
- Waiters are served FIFO. An interactive wait that times out returns 429 with `Retry-After`.

## Progress feed and SSE
- `progress_events` is one ordered stream: job lifecycle and progress, reminders, briefings, schedule decisions, and entity changes.
- Entity changes carry ids only, not content. They are written in the same transaction as the change, so a rolled-back change never appears.
- Endpoints:
  - `GET /v1/feed?after=&source=&type=`: a page of events.
  - `GET /v1/feed/stream`: live SSE.
  - `GET /v1/jobs/{id}/stream`: one job until it finishes.
- Resume with `Last-Event-ID`.
- Every stream starts with `event: stream` (its id). It sends `: keepalive` comments when idle and ends with `end`, `cancelled` or `error`. Errors never include exception text.
- **Cancel**: `POST /v1/streams/{id}/cancel`, or close the connection.
  - The producer is cancelled in both cases.
  - For job streams with `cancel_job_on_disconnect=true`, the job is cancelled too.
  - Model-backed streams (M5) use the same mechanism.

## Resumable uploads
See [API.md](API.md#resumable-uploads) for the protocol.
- The destination is boundary-checked when the upload starts and again at completion.
- Chunks are fsynced before the offset is recorded. Bytes from a chunk whose offset was never recorded are truncated, so nothing is counted twice.
- An optional SHA-256 is verified at completion.
- Unfinished uploads expire after `jobs.upload_expiry_hours`.

## Cache
- `cache_entries` holds namespace, SHA-256 of the key, JSON value, and an optional TTL.
- Keys are hashed, so private text used as a key is not stored readably.
- Used for briefings now, and for embeddings and selected model calls from M5/M6.
