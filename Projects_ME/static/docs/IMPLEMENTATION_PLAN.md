# Implementation Plan

Milestones are built strictly in order; each one ends with its tests green
together with every earlier milestone's tests (the whole suite is the
regression net). Per-milestone one-page plans (risks, assumptions, unknowns,
"how we know we are done") are in `docs/plans/Mx_PLAN.md`.

## Layering (dependencies point downward only)

```
cli/  api/                    entry points (no business rules)
  │      │
agents/  graphs/  workflows/  orchestration (LangGraph); call services + tools only
  │
tools/  (policy-checked wrappers over services)
  │
services/   application rules (tasks, calendar, notes, files, memory, knowledge...)
  │
repositories/   data access (SQLAlchemy), no rules
  │
database/   engine, sessions, models, migrations
cross-cutting: config/  observability/  security/ (boundary, policy, PII)  llm/ (gateway)  jobs/
```

## Sequence

| Step | Milestone | Main output | Exit criterion |
|---|---|---|---|
| 1 | M1 | config, observability, logging, redaction, enums/errors, tests | config + observability tests green; ruff + mypy clean |
| 2 | M2 | SQLAlchemy models, Alembic migrations, repositories, FTS5, versions/restore, optimistic locking, retention | DB tests on temp DBs, migration up/down test |
| 3 | M3 | services + FastAPI v1 (tasks, calendar w/ recurrence+tz, notes, files, workspace boundary, auth, rate/size limits, idempotency, hooks) | API tests via TestClient (no network); boundary tests vs `files/` neighbours |
| 4 | M4 | SQLite job queue, scheduler w/ missed-run policies, work limiter, SSE streaming + cancel, progress feed, resumable uploads, cache | restart/recovery tests; streaming cancel test |
| 5 | M5 | LLM gateway (registry, pricing, retry/fallback, usage), 4 agents | mocked-model tests for fallback, exhaustion, model switch checks, costs, key redaction |
| 6 | M6 | loaders, chunking, embeddings, SQLite vector store, hybrid retrieval + rerank, doc/research/tabular assistants, contradictions, eval set | retrieval eval scored and stored; boundary tests |
| 7 | M7 | LangGraph meeting analyzer, presentation creator, email assistant, durable runs/time travel, interrupt/Command/Send, critique loop, long-term memory | graph tests with fake models; resume after restart |
| 8 | M8 | policy engine (YAML rules), approvals, dry-run, tamper-evident audit, reversible PII, alerts, export/erase, security docs | security test suite |
| 9 | M9 | supervisor/router w/ learning, custom assistants, plugins, MCP, workflow language + NL creation, triggers, compensation | workflow tests incl. failure + rollback |
| 10 | M10 | run inspector, LLM-judge eval, statistical regression gate, synthetic tests, cost analytics, crash reports, fault injection, CLI, CI | full suite + coverage report + pip-audit |

## Testing strategy

* Every test runs on a fresh temp data directory (fixture `data_dir`).
* No network: model calls use deterministic fake chat models injected through
  the gateway's provider registry; the HTTP API is exercised with
  `fastapi.testclient`.
* Markers: `slow` (fault-injection subprocess kills), `live` (real API key;
  never run by default).
