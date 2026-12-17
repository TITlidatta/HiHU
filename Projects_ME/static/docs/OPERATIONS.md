# Operations

Day-to-day running of the assistant: start and stop, health, backups, upgrades, inspecting what happened, costs, crash reports and troubleshooting. Every command works on the data directory given by `--data-dir` or `LDA_DATA_DIR` (default: `%LOCALAPPDATA%\LocalDesktopAssistant` on Windows, `~/.local/share/local-desktop-assistant` elsewhere).

## Start, stop, health

| Task | Command | Notes |
|---|---|---|
| First setup | `lda init -w FOLDER` | Data directory, `config.yaml`, database. Then `lda token generate` and put the token in `.env` |
| Start the API | `lda serve [--port N]` | Loopback only unless `server.allow_non_loopback`; one server per data directory (lock file) |
| Stop it | `lda stop` | Asks the server to finish current requests and exit (`POST /v1/admin/shutdown`, token required) |
| Background work only | `lda worker` (`--once` to drain and exit) | Schedules and jobs without the API, e.g. from a system task |
| Health | `lda health` | Config, data dir, database integrity, schema, disk, token and key, server. Exit code 1 if something needs attention |

## Backups and restore

- **Automatic backups.** A consistent copy is taken before every schema migration (`backups/pre-migrate-*.db`) and before a downgrade.
- **On demand:** `lda db backup [--to FILE]`. It is safe while the server runs (SQLite backup API) and the copy is integrity-checked.
- **Restore:** `lda db restore FILE --yes`, with the server stopped:
  - the backup is checked first; a damaged file is refused and nothing changes;
  - the current database is **moved aside** to `backups/pre-restore-*.db`, never deleted;
  - the restored database is migrated to the current schema.
- **Erasure covers backups.** `lda data erase` also erases the item from every backup (see DATA_PRIVACY.md).
- Copy `backups/` and `audit-anchors.jsonl` somewhere else from time to time. Keeping the anchors elsewhere also protects the audit trail.

## Upgrades

1. `lda stop`.
2. Install the new version: `uv pip sync requirements.lock && uv pip install -e . --no-deps`, or the new wheel.
3. Start again. The database migrates automatically, after a backup. `lda db current` shows the schema.
4. To go back: `lda db downgrade REV --yes` (a backup is taken first), then reinstall the old version.

## What happened? Run inspection

Every request, job, model call, graph node, tool call and workflow step is recorded with a run id. The record holds ids, counts and sizes, never your content.

| Task | API | CLI |
|---|---|---|
| Recent executions | `GET /v1/inspect/runs?kind=graph,job,run&status=` | `lda runs list` |
| Everything about one execution | `GET /v1/inspect/runs/{id}` | `lda runs show ID` |
| Jobs | `GET /v1/jobs`, `GET /v1/jobs/{id}` | `lda jobs list`, `lda jobs show ID` |
| Audit trail | `GET /v1/audit`, `GET /v1/audit/verify` | `lda audit verify` |

An inspection shows:
- the nodes executed, with start and finish timestamps and durations;
- each node's input and output as a **safe view**: ids, numbers, statuses and sizes, with any free text replaced by `<text: N chars>`;
- model usage per model, with tokens, cost and every attempt (retries, fallbacks);
- errors, retries and tool calls with policy outcomes;
- approval decisions;
- job attempts;
- workflow steps with their undo outcome;
- checkpoint status: count, next node, whether it is waiting or can be resumed.

Error responses carry a `run_id`; quote it when you look into a problem.

## Costs

| Task | API | CLI |
|---|---|---|
| Report by model, provider, assistant and day | `GET /v1/costs/report?start=&end=` | `lda costs report` |
| Trend: daily, 7-day average, week over week | `GET /v1/costs/trends?days=30` | `lda costs trends` |
| Month-end forecast and budget | `GET /v1/costs/forecast` | `lda costs forecast` |
| What if (budget, volume, model swap) | `POST /v1/costs/what-if` | `lda costs what-if --budget 10 --volume 1.5 --swap A=B` |

The budget (`llm.monthly_budget_usd`) and daily limit (`safety.daily_spend_limit_usd`) are enforced. Spend alerts are raised as described in SECURITY_REVIEW.md. The forecasts are arithmetic on past spend, and they say so.

## Crash reports

When something fails unexpectedly, a scrubbed report is written to `<data_dir>/crash_reports/`. This covers an unhandled API error, an unexpected job exception, and an uncaught error in the server, worker or a background thread.

- A report holds the type, a scrubbed message and the stack as `file:line function`. It never holds local variables, source lines or your data.
- `lda crash list | show ID | delete ID` (or `/v1/crash-reports`).
- **Nothing is sent anywhere.** To send one report you must set `observability.crash_report_opt_in: true` **and** an HTTPS `observability.crash_report_url`, then run `lda crash upload ID`.
- The newest `observability.crash_reports_keep` reports are kept.

## Data rights

`lda data export` (everything, never `.env`), `lda data erase TYPE ID [--dry-run]` (verified), `lda data erase-all --yes` (factory reset; your workspace folders are never touched). See DATA_PRIVACY.md.

## Troubleshooting

| Symptom | Check |
|---|---|
| `503 missing_api_key` | `ANTHROPIC_API_KEY` in `.env` (or the environment), then restart. Only model features need it |
| `401` | `Authorization: Bearer <LDA_API_TOKEN>` |
| "Another instance is running" | A server or worker already uses this data directory (`server.lock`); `lda stop` |
| `lda health`: database integrity failed | `lda db restore backups/<latest>.db --yes` |
| A workflow is stuck | `lda runs show RUN_ID`: is it waiting for an approval (`/v1/workflows/pending`) or failed (retry: `POST /v1/graphs/runs/{id}/retry`)? |
| An action was refused | The response names the rule (`details.rule`); `lda policy show` |
| Costs are unexpected | `lda costs report`, then `lda runs show` on the expensive runs |
| Something crashed | `lda crash list`, `lda crash show ID` (quote the `run_id`) |

The recovery targets and how they are tested are in [RECOVERY.md](RECOVERY.md).
