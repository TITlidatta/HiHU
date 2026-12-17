# Architecture

This is the map for someone who has never seen the code: what the parts are, how a request flows through them, and where each one lives. Each topic links to a detailed document.

## In one picture

```
                         you (curl, a local UI, scripts)
                                      │  HTTP on 127.0.0.1, one bearer token
┌─────────────────────────────────────▼──────────────────────────────────────────────┐
│ api/            FastAPI app: auth, rate limit, idempotency, ETags, versioned routes │
│                 /v1/ask, /tasks, /events, /notes, /files, /knowledge, /graphs,      │
│                 /workflows, /safety, /data, /costs, /inspect, /eval, ...            │
└───────┬──────────────────────┬──────────────────────┬──────────────────────┬────────┘
        │                      │                      │                      │
┌───────▼───────┐   ┌──────────▼─────────┐  ┌─────────▼─────────┐  ┌─────────▼────────┐
│ services/     │   │ agents/            │  │ graphs/  workflows│  │ jobs/            │
│ tasks, calendar│  │ supervisor, the    │  │ LangGraph: meeting,│  │ queue, worker,   │
│ notes, files, │   │ assistants, custom │  │ presentation,     │  │ scheduler, feed  │
│ hooks, uploads│   │ assistants, tools  │  │ email, workflows  │  │ (durable jobs)   │
└───────┬───────┘   └──────────┬─────────┘  └─────────┬─────────┘  └─────────┬────────┘
        │                      │   every action        │                      │
        │             ┌────────▼───────────────────────▼────────┐             │
        │             │ safety/  policy engine (10 checks),      │             │
        │             │ approvals, previews, PII vault, alerts,  │             │
        │             │ audit anchors, export / verified erasure │             │
        │             └────────┬───────────────────────┬────────┘             │
        │                      │                       │                      │
┌───────▼──────────────────────▼───┐   ┌───────────────▼──────────────┐   ┌───▼─────────────┐
│ repositories/ + database/        │   │ llm/  one gateway: retries,  │   │ knowledge/      │
│ SQLite (WAL): versioned records, │   │ fallback, budgets, costs,    │   │ extraction,     │
│ audit hash chain, FTS5, vectors, │   │ PII pseudonymisation         │──►│ chunks, FTS +   │
│ LangGraph checkpoints, jobs      │   └───────────────┬──────────────┘   │ vectors, hybrid │
└──────────────────────────────────┘                   │ the only data    │ retrieval       │
                                                       ▼ leaving the PC   └─────────────────┘
                                                Anthropic API (your key)
```

Cross-cutting: `observability/` (spans, run ids, crash reports, run inspection), `config/` (settings and hot reload), `security/` (workspace boundary, redaction), `core/` (errors, ids, clock, locks).

## The building blocks

| Package | What it does | Details |
|---|---|---|
| `config/` | Settings from defaults, `config.yaml`, `.env`, the environment and runtime overrides. Validated, with hot reload for safe fields. | [CONFIGURATION.md](CONFIGURATION.md) |
| `container.py` | Builds every service once and wires them together (dependency injection by hand). Start here to see what exists. | — |
| `database/`, `repositories/` | SQLite with WAL and Alembic migrations (a backup before each one). Versioned, soft-deletable entities with history in `record_versions`. A hash-chained audit log. | [DATA_MODEL.md](DATA_MODEL.md) |
| `services/` | Tasks, calendar (with recurrence and time zones), notes, files (only through the workspace guard), uploads, briefing, event hooks (outbox and loopback webhooks). | [CALENDAR.md](CALENDAR.md) |
| `security/` | The workspace boundary (no path, symlink or junction escape), secret and PII redaction. | [SECURITY_REVIEW.md](SECURITY_REVIEW.md) |
| `jobs/` | A durable SQLite job queue: leases, heartbeats, retries, crash recovery, a scheduler with missed-run policies, a progress feed (SSE), and a work limiter. | [JOBS.md](JOBS.md) |
| `llm/` | **The only way to call a model**: retries, fallback order, budget, cost accounting, PII placeholders, streaming. `costs.py` holds the analytics. | [LLM.md](LLM.md) |
| `agents/` | The tool-using assistants (general, task, calendar, docs, research, tabular), approvals, conversations, custom assistants, and the **supervisor** behind `/v1/ask`. | [AGENTS.md](AGENTS.md), [ORCHESTRATION.md](ORCHESTRATION.md) |
| `knowledge/` | Extraction (PDF, DOCX, XLSX, HTML, OCR hook), chunking, embeddings, an FTS5 + vector hybrid search, conflicts, injection flags. | [RETRIEVAL.md](RETRIEVAL.md) |
| `memory/` | The profile and long-term memory with provenance. | [MEMORY.md](MEMORY.md) |
| `graphs/` | LangGraph runtime (durable runs, `interrupt()`, replay, branch) and the meeting, presentation and email graphs. | [GRAPHS.md](GRAPHS.md) |
| `workflows/` | The workflow language, its validator, actions with undo, the interpreter graph, triggers. | [WORKFLOWS.md](WORKFLOWS.md) |
| `tools/` | Custom tools (plugins) and local MCP servers, one catalogue. | [ORCHESTRATION.md](ORCHESTRATION.md) |
| `safety/` | The policy engine, previews, PII vault, security monitor, audit anchors, data export and verified erasure. | [SECURITY_REVIEW.md](SECURITY_REVIEW.md), [DATA_PRIVACY.md](DATA_PRIVACY.md) |
| `observability/` | Spans with run and correlation ids (JSONL plus a SQLite index), structured logs, crash reports, run inspection. | [OPERATIONS.md](OPERATIONS.md) |
| `evaluation/` | Retrieval evaluation, LLM evaluation with a statistical release gate, synthetic tests. | [EVALUATION.md](EVALUATION.md) |
| `api/`, `cli/` | The HTTP API and the `lda` command. | [API.md](API.md), [OPERATIONS.md](OPERATIONS.md) |

## How a request flows

**"Move my 3pm meeting to Friday" through `POST /v1/ask`:**
1. The middleware checks the token and the rate limit, and starts an observability run (`run_...`).
2. The **supervisor** graph routes the request. It checks for an `@name` or a learned correction first; otherwise one structured model call picks the calendar assistant.
3. The calendar assistant's tool loop asks the model, through the **gateway**, which replaces names and e-mails with placeholders before anything leaves the machine. The model asks for the tool `move_occurrence`.
4. The **policy engine** decides before the tool runs. It identifies the actor, action and target, then checks the workspace, sensitivity, spending, rules and the approval need. Moving an existing event is high risk, so in `auto` mode it becomes an **approval** with a preview; nothing changes yet. The decision is audited.
5. You approve (`POST /v1/approvals/{id}/apply`). The policy is checked again, the calendar service changes the event in one transaction (history row, outbox event, audit entry), and hooks and triggers are notified.

**A workflow run** (`POST /v1/workflows/{id}/run`):
1. A job runs the LangGraph `workflow` graph, one step per checkpoint.
2. Each action goes through the policy engine, and each side effect carries an idempotency key.
3. An approval step pauses the run with `interrupt()` until you answer.
4. A failure undoes completed steps, newest first, and reports what could not be undone.

## Principles that shape the code

- **Local first.** One SQLite file, loopback only, no external services except the model calls you configure.
- **One path per concern.** One gateway for models, one policy engine for actions, one workspace guard for files, one audit trail.
- **Durable by default.** Jobs, graph runs, workflow steps and approvals survive restarts. Retries never duplicate side effects.
- **Private by default.** Logs, spans, audit entries, crash reports and run inspection hold ids, counts and sizes, never your content.
- **Verifiable.** Every milestone lists tests and live checks in [MILESTONE_STATUS.md](MILESTONE_STATUS.md), and each decision and its reason are in [ASSUMPTIONS_AND_DECISIONS.md](ASSUMPTIONS_AND_DECISIONS.md).

## Where to change things

| You want to… | Look at |
|---|---|
| add an API route | `api/routes/*.py` (one file per area), registered in `api/app.py` |
| add an assistant tool | `agents/*_agent.py` (`ToolSpec` with `action` and `target`); the policy engine sees it automatically |
| add a workflow action | `workflows/actions.py` (`ActionSpec` with an undo, if it can be undone) |
| change what needs approval | your rules file (`safety.policy_file`; see SECURITY_REVIEW.md), not code |
| add a setting | `config/settings.py` (mark it hot or cold) |
| change the schema | `database/models.py`, then `alembic revision --autogenerate --rev-id NNNN` |
