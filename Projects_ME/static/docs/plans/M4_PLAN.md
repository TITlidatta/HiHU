# M4 plan: Jobs, scheduling, streaming, uploads

**Risks**
- The laptop sleeps through the 8:00 briefing, then wakes up and sends five briefings, or none.
- The process dies mid-job: the job is stuck "running" forever, or runs twice and the duplicate result wins.
- Two workers take the same job.
- A burst of background indexing makes chat replies wait.
- A user presses "stop", but the model keeps generating (and billing) for a closed window.
- A 200 MB upload over café wifi drops at 90%, and the user starts again from zero; or a retried chunk is written twice.
- A reminder is lost because the app was closed at the time.

**Assumptions**
- One server process per data directory (enforced with a lock file).
- Personal-scale load: tens of schedules, a few thousand jobs a day at most.

**Decisions** (AD-29 to AD-35)
- SQLite queue with leases, heartbeats and fencing.
- Missed-run policies per schedule, with a grace window.
- Two-pool work limiter.
- One unified feed table.
- SSE with a producer task and explicit cancel.
- tus-like uploads with fsync before the offset commit.
- Hashed-key cache.

**Done when**
- Concurrency test: no job is claimed twice.
- A real killed process: the job is finished on restart, and the database integrity check passes.
- Retry with backoff, dead-letter, manual retry, permanent errors and timeouts all tested.
- Cancelling pending jobs, running async jobs and running sync jobs all tested.
- Three days off: `run_once` gives one coalesced run, `run_late` one run per missed occurrence (capped), and `skip` none. The next run is in the future, in local time.
- DST-correct daily schedule; repeated ticks and crash-mid-tick never double a run.
- A background-saturated limiter still serves interactive work.
- SSE: progress order, resume with Last-Event-ID, cancel from another request, disconnect cancels the producer, keepalive.
- Upload: resume after a dropped response; crash between write and offset; checksum mismatch; boundary refusal before any byte is sent.
- End to end on a real server: live feed, a reminder firing, a second server refused, a job cancelled on disconnect.
