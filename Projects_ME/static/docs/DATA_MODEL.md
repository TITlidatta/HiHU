# Data model

All persistent state lives in the data directory (`LDA_DATA_DIR`):

| File | Contents | Owner |
|---|---|---|
| `assistant.db` | All application data (tables below) | Alembic migrations |
| `assistant.db` → `checkpoints`, `writes` | LangGraph checkpoints (durable runs), same file; DDL from migration 0006 | `langgraph-checkpoint-sqlite` (data), Alembic (schema) |
| `observability/YYYY/MM/DD.jsonl` | Activity records | Observability component |
| `logs/assistant.log*` | Scrubbed application logs | logging |
| `artifacts/`, `uploads/`, `backups/`, `exports/`, `crash_reports/` | Files produced by the system | services |

## Tables (assistant.db)

| Table | Purpose | Versioned | Soft delete |
|---|---|---|---|
| projects | Alpha, Beacon ... | yes | yes |
| tasks | to-dos, with optional parent task, project, owner, `dedup_key` for idempotent creation | yes | yes |
| events, event_exceptions | calendar events, RRULE recurrence, per-occurrence exceptions | yes | yes |
| notes | notes with tags | yes | yes |
| conversations, messages | chat history; messages are append-only | conversation yes | conversation yes |
| files | metadata of workspace files | yes | yes |
| workflows | user workflow definitions | yes (every edit is a version) | yes |
| memories | long-term facts with provenance | yes | yes |
| llm_usage | every model attempt: tokens incl. cache read/write, cost, status, stop reason, requested model, fallback; **no prompt/reply text** (M5, migration 0004) | no (append-only) | no |
| jobs | durable job queue | no | no |
| execution_records | SQLite index of observability records | no | no |
| audit_log | hash-chained record of actions and decisions | no (append-only) | no |
| record_versions | snapshot after every change of a versioned record | n/a | n/a |
| idempotency_keys | stored responses of idempotent API writes | no | no |
| event_outbox, hooks | transactional outbox and loopback webhooks (M3, migration 0002) | no | no |
| schedules | recurring/one-off work with missed-run policy (M4, migration 0003) | no (audited) | no |
| progress_events | unified progress feed; SSE cursor (M4) | no (append-only) | no |
| uploads | resumable uploads; bytes in `uploads/<id>.part` (M4) | no | no |
| cache_entries | hashed-key result cache with TTL (M4) | no | no |
| approvals | proposed agent actions: exact arguments, summary, status pending/applying/applied/failed/rejected/expired, result (M5, migration 0004) | no (audited) | no |
| knowledge_sources | folders chosen for indexing (workspace, folder, recursive, include globs) (M6, migration 0005) | no (audited) | no |
| documents | one row per file seen: path, kind, size, mtime, sha256, sensitivity, status (indexed, duplicate, needs_ocr, empty, unsupported, error, skipped_sensitivity, missing), duplicate links, embedder; **skipped documents keep no content, title or hash** | no | no |
| doc_chunks, doc_chunks_fts | passages with locator, heading, vector (float32 BLOB) and `suspicious` flag; FTS5 index kept in step by triggers | no | no |
| index_runs | each index pass: counts, status (running/completed/failed/cancelled/interrupted) | no | no |
| eval_runs | retrieval evaluation runs: dataset hash, settings, metrics, per-question results (no document text) | no | no |
| graph_runs | workflow runs (M7, migration 0006): graph, thread, status queued/running/waiting/completed/failed/cancelled, mode start/resume/retry/replay/branch, parent run, checkpoint ids, result, error and kind, pending interrupts and expiry, visited nodes. Raw input is kept only until the run settles | no | no |
| checkpoints, writes | LangGraph `SqliteSaver` tables; purged with the run after `graphs.retention_days` | no | no |
| meetings, meeting_items | analysed meetings (by transcript SHA-256, series, date, report) and their items (stable key, kind, owner and reason, deadline, status, linked task) | no | no |
| email_drafts | prepared replies: subject, body, status `draft` or `discarded` only, run id, sensitive decision. **Never sent** | yes (If-Match) | no |
| artifacts | generated files (presentations): path under `artifacts/`, SHA-256, run id | no | no |
| memory_sources | every source of a memory: kind, reference, excerpt, confidence, time (M7); `memories` gained status, conflict_with, valid_until, last_confirmed_at | no | no |

Outside the database: `profile.json` in the data dir holds the user's profile and preferences (M5; validated, written atomically).

Later milestones add tables through new migrations (see `src/assistant/database/migrations/versions/`).

## What happens when something is deleted

Deleting from the API or an assistant is a **soft delete**: the item disappears
from lists and search, can be restored from the recycle bin
(`POST /v1/<kind>/{id}/undelete`), and is **purged** (removed for good, with its
edit history) after `retention.deleted_items_days` (default 30).

When an item is purged:

| Deleted | Linked items |
|---|---|
| a project | its tasks, notes and events **stay** and become "no project". They are your content, not the project's. |
| a task | its sub-tasks are removed too |
| an event | its one-off exceptions (moved/cancelled occurrences) are removed too |
| a conversation | its messages are removed too |
| a workflow | its run history is removed too (M9) |
| anything | audit entries about it **stay** (audit is kept by default); memories that cite it as their source keep the provenance text but are flagged when the user erases the source (M8) |

## Two writers, one record

Every versioned record has an integer `version`. A write must say which version
it was based on (`If-Match: "3"` header on the API).

* Still at that version: the write applies, `version` +1.
* Changed meanwhile:
  * the two writers changed **different fields**: both changes are kept;
  * they changed the **same text field** (note body, description) on
    **different lines**: a line-based three-way merge keeps both;
  * otherwise: **409 Conflict**; nothing is written; the response contains the
    current record and the conflicting fields so the client can decide.

The final compare-and-swap (`UPDATE ... WHERE version = n`) is atomic, so even
two writers racing in the same millisecond cannot both win. Tested with real
threads in `tests/integration/test_data_layer.py`.

Why not last-writer-wins: it silently loses the user's work. Why not locks:
holders would keep them across slow LLM calls.

## History

Every create/update/delete/restore writes a snapshot to `record_versions` in
the same transaction. "Restore version 1" brings back the old content as a
**new** version, so the history of the restore itself is visible.

## Search

FTS5 indexes for notes (title, body), tasks (title, description) and messages
(content), maintained by triggers in the same transaction as the data.
`unicode61 remove_diacritics 2` (so "cafe" finds "Café"); user input is always
quoted so FTS syntax in a pasted message cannot manipulate the query.

Document passages (`doc_chunks_fts`, M6) use the same tokenizer and are always queried
together with a permission-filtered list of document ids; see [RETRIEVAL.md](RETRIEVAL.md).

## Retention (plain language)

See `lda retention explain`, or `services/retention.py`:

* Deleted items: recycle bin for 30 days, then gone with their history.
* Edit history: kept 365 days, at most 50 versions per item; the latest is always kept.
* Finished jobs: cleared after 30 days. Activity records: 90 days.
* Conversations and audit: kept until you delete them (configurable).

## Safety tables (M8, migration 0007)
| Table | Holds | Never holds |
|---|---|---|
| `security_counters` | Hourly counts per (kind, key): file access, denied paths, failed logins, policy denials, injection flags. Purged after 30 days | Paths, content |
| `alerts` | kind, severity, key (an actor or `llm`), window, message, details (counts and thresholds), status. Unique per (kind, key, window) | Content |
| `pii_vault` | (conversation_id, token) → kind and original value, so pseudonyms are consistent across turns. Deleted with the conversation; orphans are purged daily | — |
| `erasure_receipts` | Target, counts per table and place, where it searched, SHA-256 fingerprints, verified flag | The erased values |
| `approvals.preview`, `approvals.policy` | The dry-run preview and the policy decision behind an approval | — |

`audit-anchors.jsonl` (outside the database) records the audit head `{ts, seq, hash, reason}`, append-only.

## Orchestration and workflow tables (M9, migration 0008)
| Table | Holds |
|---|---|
| `custom_assistants` | User-defined assistants (versioned in `record_versions` as `custom_assistant`). Unique name; a deleted assistant frees its name. |
| `workflows` | Workflow definitions. Existed since 0001; 0008 adds `source`, `request_text` and `approved_at`. Versioned as `workflow`; `approved_version` is the version approved for real runs. |
| `workflow_steps` | One row per executed step of a run, unique (run, step path): status, attempts, whether it can be undone, its compensation outcome, the ids it touched, and a short summary. Never full content. |
| `trigger_state` | Polling state (folder listings, fired calendar occurrences) and the exactly-once markers of trigger firings (`run:<dedup key>` → run id). |
| `routing_examples` | Routing corrections: request text, the right assistants, what the router chose, and how often each was reused. |
| `trusted_tools` | Trusted custom tools and the SHA-256 their folder had when trusted. |

Workflow and supervisor runs are `graph_runs` (graphs `workflow` and `supervisor`), with LangGraph checkpoints in the same database. Outbox event payloads now also carry `actor`, which workflow triggers use to ignore workflow-made changes.

## Evaluation, crash reports (M10)
- **`eval_runs`.** `kind = llm` rows hold LLM evaluation runs: config (model, prompt and assistant versions), per-category metrics with Wilson intervals, and per-item results with their checks. They hold check names and short details, not model replies.
- **Crash reports.** These are files, not tables: `<data_dir>/crash_reports/crash_*.json`, scrubbed, the newest `observability.crash_reports_keep` kept.
- **`server.json`.** While `lda serve` runs, it holds the pid, host and port (used by `lda stop` and `lda health`).

## Durability

WAL mode + `synchronous=NORMAL`: an application crash never loses committed
data and never corrupts the file; a power cut can lose at most the last
transaction. Writes use `BEGIN IMMEDIATE` and `busy_timeout` so writers queue
rather than fail. Schema upgrades run automatically at startup after a
consistent backup (`backups/pre-migrate-<rev>-<ts>.db`).
