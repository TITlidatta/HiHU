# Workflow graphs (M7)

Three assistants run as **LangGraph `StateGraph`s**. They are not hand-written loops: retries, fan-out, approvals, checkpoints, replay and branching all use LangGraph's own machinery (`RetryPolicy`, `Send`, `interrupt()`, `Command`, `SqliteSaver`, `get_state_history`).

| Graph | What it does | Waits for you when… |
|---|---|---|
| `meeting` | Turns a transcript into decisions, action items, owners, deadlines, risks, metrics, conflicts and trends; creates tasks; tracks commitments across meetings | tasks are about to be created (`graphs.meeting_require_approval`, default on) |
| `presentation` | Builds a self-contained HTML deck from a topic or document, following the brand folder | `presentation.require_review` is on (default off) |
| `email` | Analyses a thread and **prepares** a reply. **It never sends anything**: there is no send route, tool or code path | the draft contains sensitive values (bank account, IFSC, address, phone, …) |

Code: `src/assistant/graphs/` (`runtime.py`, `meeting.py`, `presentation.py`, `email.py`, `memory_graph.py`, `common.py`, `dates.py`).
Print any graph's live diagram with `lda graphs list --mermaid meeting` or `GET /v1/graphs?mermaid=true`.

## Runtime

```
POST /v1/meetings/analyze ─► graph_runs row (queued) ─► job "graph.run" ─► GraphRuntime.execute
                                                                      │  app.stream(..., stream_mode=["updates","custom"])
                                                                      ├─► feed: graph.node / graph.progress events
                                                                      └─► settle: completed | waiting | failed
```

- **Ids.** Every run has a stable `run_id` (`gr_…`) and a `thread_id` (`<graph>-<run_id>`). Replays and branches create a new run on the *same* thread. The run id is stored in each checkpoint's metadata, so a run's history can be told apart from its branches.
- **Checkpointer.** `SqliteSaver` in the same `assistant.db`. Its `checkpoints` and `writes` tables are created by migration **0006** with the saver's exact DDL, so they are migrated, backed up and restored with the app. `SqliteSaver.setup()` is idempotent on top of that.
- **One run per thread at a time.** A per-thread lock; a second executor gets a temporary `thread_busy` error and the job retries.
- **Limits.** `graphs.recursion_limit` (60) and `graphs.max_parallel_workers` (4, LangGraph's `max_concurrency`) apply to `Send` fan-out. `graphs.run_timeout_seconds` (1800) is checked between steps, and so is cancellation.
- **Input privacy.** The raw input (transcript, thread) is kept in the run row only until the run settles. The API never shows it: `input` holds the source, a character count and a SHA-256.
- **Tracing off.** `assistant.graphs` forces the LangSmith/LangChain tracing variables to `false`. Nothing about a run leaves the machine. The only outbound traffic is model calls through the LLM gateway, which redacts PII.

## Failures

| Kind | Examples | What happens |
|---|---|---|
| temporary | rate limit, overload, timeout, connection, malformed JSON from the model (`llm_bad_output`) | The node's `RetryPolicy` retries (`graphs.node_max_attempts`, backoff from `retry_initial_seconds`). If it still fails, the job is retried. The run then fails with `error_kind: temporary` and can be retried |
| permanent | missing API key, budget, validation, permission denied, refusal | No retry. The run fails with `error_kind: permanent` and a message that names the cause, e.g. *"Every part of the transcript failed to analyse: ANTHROPIC_API_KEY is not set…"* |

- `POST /v1/graph-runs/{id}/retry` continues from the **last checkpoint**. Work already finished (for example extracted segments) is not redone.
- **Crash recovery.** If the process dies mid-run, the job lease expires and the job is picked up again. The run is still `running` and has newer checkpoints, so it continues from the latest one instead of starting over.

## Human in the loop

A node calls `interrupt(payload)`. The run settles as `waiting`, with `pending` and `pending_expires_at` (`graphs.interrupt_timeout_hours`, 72).

```
GET  /v1/graph-runs/pending                         → [{run_id, pending:[{id, value:{type:"confirm_tasks", items:[…]}}]}]
POST /v1/graph-runs/{id}/resume {"response": {"action": "approve", "keys": ["a012-1"], "edits": {...}},
                                 "interrupt_id": "…"}  → 202
```

- `resume` is compare-and-set on `status == "waiting"`. A second resume gets **409 `not_waiting`**, so the side effect cannot run twice.
- Task creation is idempotent anyway: `dedup_key = meeting:<sha>:<item key>`.
- **Reject** creates nothing. **Invalid answers** are treated as rejection. **Timeout:** the `graph.sweep` job resumes expired runs with `{"action": "timeout"}`, which also creates nothing. The sweep schedule is created only once a run is waiting.
- Email: any answer other than `approve` **masks** the sensitive values (`…7891`).

`Command` is used in all its forms:
- `Command(update=…, goto="finish")`: `load` skips a transcript already analysed.
- `Command(goto=…)`: `route_tasks` and `check_sensitive`.
- `Command(resume=…)`: resuming.
- `Command(update=…)` with a checkpoint: branching.

## Fan-out with `Send`

```mermaid
graph LR
  segment -. Send per segment .-> extract
  extract --> gather
  gather -. re-Send failed temporary segments, bounded .-> extract
  gather --> merge
```

- Each `extract` worker catches its own failure into `extractions[segment]`, merged by a dict reducer. One bad segment does not lose the others.
- `gather` re-sends only the segments that failed temporarily, for at most `graphs.worker_retry_rounds` rounds. The report's `partial` field lists the segments and utterances that could not be read.
- Presentation research (`research`) and slide writing (`write_slide`) fan out the same way.

## Bounded critique loops

- Email: `draft → critique ⇄ revise` (at most `graphs.max_revisions`, 2).
- Presentation: `brand_check ⇄ revise_slides`, then deterministic `enforce` (word/bullet limits, sentence case, no ALL CAPS, closing slide with owners and dates).
- The loops end even if the model never satisfies the critic.

## Durable runs: inspect, replay, branch, compare

| Endpoint | What |
|---|---|
| `GET /v1/graph-runs/{id}/checkpoints` | The run's checkpoint history (id, step, node, next) |
| `GET /v1/graph-runs/{id}/checkpoints/{cp}` | State values at that checkpoint |
| `GET /v1/graph-runs/{id}/state` | Current state, next nodes and pending interrupts |
| `POST …/replay {"checkpoint_id"}` | Re-run from that checkpoint (time travel) as a new run |
| `POST …/branch {"checkpoint_id", "update": {...}}` | Fork with edited state (only the graph's `editable` keys) |
| `GET /v1/graph-runs/compare?a=&b=` | Differences between two runs' results |
| `POST …/cancel` | Stop at the next step boundary |

Retention: finished runs and their checkpoints are purged after `graphs.retention_days` (90) by the maintenance job, using `saver.delete_thread`.

## Meeting graph

```mermaid
graph TD
  load -->|known transcript| finish
  load --> parse --> segment -.Send.-> extract --> gather --> merge --> summarize --> resolve_owners
  resolve_owners --> deadlines --> ambiguities --> history --> trends --> conflicts --> route_tasks
  route_tasks -.-> confirm_tasks -.-> create_tasks --> save
  route_tasks -.-> create_tasks
  route_tasks -.-> save
  confirm_tasks -.-> save
  save --> memory[[memory subgraph]] --> finish
```

The steps:
1. **Parse.** Headers (Meeting, Date, Attendees), `[mm:ss]` stamps, inline speakers, first-name aliases, timezone names.
2. **Extract.** Per segment, with a strict JSON schema; the model's metric values are checked against the quoted line.
3. **Merge.** Stable keys `a{utterance}-{n}`.
4. **Owners.** Explicit handover, "I will", addressed requests, tentative and unassigned, each with a reason.
5. **Deadlines.** Rule-based (`dates.py`: ISO, "before Friday", "end of month", "next week", "by next meeting"…), resolved in the meeting's timezone. A reply from the addressee within two utterances can set the deadline.
6. **Ambiguities, history, trends and conflicts.**
   - Ambiguities: vague deadlines, unassigned items.
   - History: recurring items, reassignments, commitments still open from earlier meetings in the same series.
   - Trends: metric series.
   - Conflicts: targets, deadlines, decisions and owners that changed. They are **reported, never silently resolved**.
7. **Tasks.** Approval, then idempotent task creation.
8. **Save, then memory.** Meeting and items are upserted by transcript hash and item key. Item status follows its task (`meetings.sync`).

**Reprocessing the same transcript** short-circuits at `load`: no new tasks, no new items (`force: true` re-analyses, still without duplicates).

## Presentation graph

The path through the graph:

`load_brand → analyze_document → plan_research → Send research → outline → Send write_slide → charts → images → brand_check ⇄ revise_slides → enforce → review → render → validate → store`

- **Brand.** From `presentation.brand_dir` (`ws:folder` or a path): colours, limits, case rules, logo (SVG sanitised, inlined as a data URI), and the section outline from `*outline*.md` (template inheritance: `BrandDeckTemplate` extends `BaseDeckTemplate`).
- **Charts.** Inline SVG, and only from numbers found in the sources. An unsourced number is dropped.
- **Images.** Only if `presentation.image_provider: command` is configured. The command runs without a shell and without any `*_KEY`/`*_TOKEN` in its environment, and its output is type-checked.
- **Public decks.** `audience: public` uses public sources only.
- **Output.** One HTML file with a strict CSP meta tag and no JavaScript, stored under `artifacts/presentations/`. Download is `GET /v1/artifacts/{id}/download`, served with `Content-Security-Policy: default-src 'none'` and `nosniff`.

## Email graph

`parse_thread → detect_sensitive → analyze → draft → critique ⇄ revise → check_sensitive → (confirm_sensitive) → save → memory → finish`

- Input is pasted text, a thread JSON or `.eml`, or a workspace file.
- Text sent to the model is pseudonymised by the gateway.
- Drafts are stored as `email_drafts` with status `draft` or `discarded` only. The API rejects `status: "sent"` with 422, and `openapi.json` has no path containing "send".
- Every report carries `sent: false` and a note saying that nothing was sent.

## Example trace (meeting, from the live check)

```
POST /v1/meetings/analyze            → 202 {status: queued}
feed: graph.node load, parse, segment, extract×4, gather, merge, … route_tasks, confirm_tasks
run → waiting, pending[0].value.type = "confirm_tasks"
POST /v1/graph-runs/{id}/resume      → 202 ; again → 409 not_waiting
run → completed (21 checkpoints) ; /v1/meetings/commitments → 5
same transcript again                → completed, nodes = [load, finish]
```
