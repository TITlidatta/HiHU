# Local API

The server listens on `http://127.0.0.1:8765` (start it with `lda serve`). Interactive docs are at `/docs`, and the OpenAPI schema is at `/openapi.json`.

## Authentication
- One token, read from `LDA_API_TOKEN` (env or `.env`). Generate one with `lda token generate`.
- Send it as `Authorization: Bearer <token>` or `X-API-Token: <token>`. The comparison is constant-time.
- Public without a token: `/v1/health`, `/v2/health`, `/docs`, `/openapi.json`.
- Health never reveals secrets. It reports only whether an LLM key is configured.
- The server refuses to start without a token.
- The server refuses non-loopback hosts unless `server.allow_non_loopback: true` is set.
- The `Host` header must be a loopback name. This blocks DNS-rebinding attacks from web pages.

## Errors
Every error has the same shape:

```json
{"error": {"code": "version_conflict", "category": "conflict", "message": "...",
           "retryable": false, "details": {...}}, "run_id": "run_..."}
```

| Status | When |
|---|---|
| 401 | missing or wrong token |
| 403 | workspace or policy denial (the message is always generic for paths) |
| 404 | not found, or a path that is outside the boundary |
| 409 | version conflict (`details.current` holds the current record), or an idempotent request still in progress |
| 413 | body larger than `api.max_request_bytes` |
| 422 | validation, unknown fields, or an Idempotency-Key reused with a different request |
| 428 | update without `If-Match` |
| 429 | rate limited; see `Retry-After` |

Every response carries `X-Run-ID`. Look it up with `GET /v1/runs/{run_id}` to see what happened. An `X-Correlation-ID` you send is recorded with the run.

## Concurrency: ETag and If-Match
- `GET` returns `ETag: "<version>"`.
- `PATCH` and `DELETE` require `If-Match` with that value.
- If the record changed in between:
  - Edits to different fields are merged automatically. The response says `merged: true` and lists `auto_merged_fields`.
  - Note bodies get a line-based three-way merge.
  - Overlapping edits return 409 with the current record. Nothing is written.

## Idempotency
- Send `Idempotency-Key: <any unique string ≤120 chars>` on POST, PUT, PATCH or DELETE.
- Replay of the same key and the same request returns the original response, with header `Idempotent-Replayed: true`.
- The same key with a different body returns 422.
- The same key while the first request is still running returns 409.
- The key is also passed to the service as a dedup key. A retry after a crash, when the stored response was lost, still creates nothing twice.
- Keys expire after `api.idempotency_ttl_hours`.

## Resources (v1)
| Area | Routes |
|---|---|
| Tasks | `GET/POST /v1/tasks`, `GET /v1/tasks/prioritized`, `GET/PATCH/DELETE /v1/tasks/{id}`, `POST …/complete`, `…/reopen`, `…/undelete`, `GET …/history`, `POST …/restore/{version}` |
| Events | `GET/POST /v1/events`, `GET /v1/events/occurrences?start&end`, `GET /v1/events/clashes?start&end`, `POST /v1/events/import/ics` (`text/calendar` body), `GET/PATCH/DELETE /v1/events/{id}`, `POST …/occurrence` (move or cancel one), `…/undelete`, `…/history` |
| Notes | `GET/POST /v1/notes`, `GET /v1/notes/search?q`, `GET/PATCH/DELETE /v1/notes/{id}`, `…/undelete`, `…/history`, `…/restore/{version}` |
| Files | `GET /v1/files/workspaces`, `GET /v1/files/{ws}/list|stat|read?path=`, `PUT /v1/files/{ws}/write?path=` (optional `expected_sha256`), `POST /v1/files/{ws}/move|rename|mkdir`, `DELETE /v1/files/{ws}?path=` (moves to trash), `POST /v1/files/trash/{id}/restore`, `GET /v1/files/{ws}/search?q` |
| Jobs | `GET /v1/jobs`, `POST /v1/jobs` (user-enqueuable kinds only), `GET /v1/jobs/kinds`, `GET /v1/jobs/stats`, `GET /v1/jobs/{id}`, `POST …/cancel`, `POST …/retry`, `GET …/stream` (SSE; `cancel_job_on_disconnect`) |
| Schedules | `GET/POST /v1/schedules`, `GET/PATCH/DELETE /v1/schedules/{id}`, `POST …/run` |
| Reminders | `GET/POST /v1/reminders`, `DELETE /v1/reminders/{id}` |
| Feed | `GET /v1/feed`, `GET /v1/feed/stream` (SSE), `GET /v1/streams`, `POST /v1/streams/{id}/cancel` |
| Briefing | `GET /v1/briefing?day=` |
| Uploads | `POST /v1/uploads`, `GET/PATCH/DELETE /v1/uploads/{id}`, `POST …/complete` |
| Assistants | `GET /v1/assistants`, `POST /v1/assistants/{name}/chat`, `POST /v1/assistants/{name}/chat/stream` (SSE) — see [AGENTS.md](AGENTS.md) |
| Conversations | `GET /v1/conversations`, `GET/DELETE /v1/conversations/{id}`, `GET …/messages`, `POST …/messages/{seq}/pin` |
| Approvals | `GET /v1/approvals?status=`, `GET /v1/approvals/{id}`, `POST …/apply` (idempotent), `POST …/reject` |
| Profile & memory | `GET/PUT/PATCH /v1/profile`, `GET/POST /v1/memories?status=`, `GET /v1/memories/stale`, `GET /v1/memories/graph?entity=`, `GET /v1/memories/{id}` (ETag), `GET …/why`, `PATCH …` (If-Match; correction), `POST …/merge`, `POST …/resolve`, `DELETE /v1/memories/{id}[?erase=true]` — see [MEMORY.md](MEMORY.md) |
| Workflow graphs (M7) | `GET /v1/graphs[?mermaid=true]`, `POST /v1/graphs/{graph}/runs`, `GET /v1/graph-runs?graph&status`, `GET /v1/graph-runs/pending`, `GET /v1/graph-runs/compare?a&b`, `GET /v1/graph-runs/{id}`, `GET …/state`, `GET …/checkpoints[/{cp}]`, `POST …/resume` (409 if not waiting), `…/retry`, `…/cancel`, `…/replay`, `…/branch` — see [GRAPHS.md](GRAPHS.md) |
| Meetings (M7) | `POST /v1/meetings/analyze` (202, run), `GET /v1/meetings`, `GET /v1/meetings/{id}`, `GET /v1/meetings/commitments`, `POST /v1/meetings/items/{id}/status` |
| Presentations & artifacts (M7) | `POST /v1/presentations` (202, run), `GET /v1/artifacts`, `GET /v1/artifacts/{id}`, `GET …/download` (CSP `default-src 'none'`, `nosniff`), `DELETE /v1/artifacts/{id}` |
| Email drafts (M7) | `POST /v1/emails/analyze` (202, run), `GET /v1/emails/drafts`, `GET/PATCH/DELETE /v1/emails/drafts/{id}` (ETag / If-Match). **There is no send endpoint**; `status` accepts only `draft` or `discarded` |
| Knowledge | `GET/POST /v1/knowledge/sources`, `DELETE /v1/knowledge/sources/{id}`, `POST …/{id}/index` (job), `POST /v1/knowledge/rescan`, `POST /v1/knowledge/rebuild` (jobs), `GET /v1/knowledge/runs`, `GET /v1/knowledge/stats`, `GET /v1/knowledge/documents`, `GET /v1/knowledge/documents/{id}?passages=`, `POST /v1/knowledge/search` (`explain`, `conflicts`), `POST /v1/knowledge/context`, `POST /v1/knowledge/eval/retrieval`, `GET /v1/knowledge/eval/runs[/{id}]`, `GET /v1/knowledge/eval/compare?base&new` — see [RETRIEVAL.md](RETRIEVAL.md) |
| LLM | `GET /v1/llm/models`, `GET /v1/llm/status` (never returns the key), `GET /v1/llm/usage?since=` — see [LLM.md](LLM.md) |
| System | `GET /v1/health`, `GET/PATCH /v1/config`, `POST /v1/config/reload`, `POST /v1/retention`, `GET /v1/search?q`, `GET/POST/DELETE /v1/hooks`, `GET /v1/audit`, `GET /v1/audit/verify`, `GET /v1/runs/{run_id}` |

Times must include a UTC offset. Naive datetimes are rejected with 422.

## Streaming (SSE)
Streaming endpoints return `text/event-stream`. The first event is `stream`, carrying `{"stream_id": ...}`. Send `POST /v1/streams/{stream_id}/cancel` to stop a stream from elsewhere; closing the connection also stops it. Events carry `id:`, and reconnecting with `Last-Event-ID` resumes after that event. See [JOBS.md](JOBS.md).

## Resumable uploads
1. `POST /v1/uploads {"workspace","path","size","sha256"?,"overwrite"?}` returns `{"id","offset":0}`. The path is boundary-checked here.
2. `PATCH /v1/uploads/{id}` with header `Upload-Offset: <offset>` and the raw chunk as the body. Chunks may be at most `api.max_upload_chunk_bytes`. A wrong offset returns 409, with `details.offset` set to the server's offset.
3. `GET /v1/uploads/{id}` returns the offset to resume from after a dropped connection or a restart.
4. `POST /v1/uploads/{id}/complete` verifies size and SHA-256, then places the file atomically. A checksum mismatch returns 422 and writes nothing.

## Hooks (outgoing webhooks)
- Register them with `POST /v1/hooks {"target": "http://127.0.0.1:9000/x", "events": ["task.*"]}`.
- Targets must be loopback URLs. Data never leaves the machine through a hook.
- Events are written to an outbox **in the same transaction** as the change. A rolled-back change therefore never fires a hook.
- Delivery is retried with backoff, up to 5 attempts.
- Each delivery carries `X-LDA-Event` and `X-LDA-Signature: sha256=<HMAC(secret, body)>`. The secret is returned once, at creation.

## Safety, alerts and data rights (M8)
- `GET /v1/safety/policy` returns the locked rules, your rules (and whether the file is valid) and the defaults.
- `POST /v1/safety/policy/validate {text}` checks a rules file without saving it.
- `POST /v1/safety/evaluate {assistant, action, resource, risk, external, spends, tainted, mode}` returns the decision with its 10 checks. Nothing runs and nothing is recorded.
- `POST /v1/safety/preview {assistant, tool, input, write_mode}` returns the dry-run preview of one tool call: action, target, `changes[{field, from, to}]`, permissions, side effects and the decision.
- `GET /v1/alerts?status=open|acknowledged` returns alerts plus this hour's counters. `POST /v1/alerts/{id}/ack` acknowledges one; `POST /v1/alerts/check` runs the checks now.
- `POST /v1/data/export` queues a `data.export` job (202). `GET /v1/data/exports` lists exports.
  - `GET /v1/data/exports/{name}` downloads a zip, served with `Cache-Control: no-store`. Names are validated.
  - `DELETE /v1/data/exports/{name}` deletes one.
- `POST /v1/data/erase {target_type, target_id, dry_run=true, include_tasks, delete_file}` erases an item. It is a **dry run by default**. A real erase is checked by the policy (`data.erase`) and returns the verification and a receipt id.
- `GET /v1/data/erasures` lists the receipts (counts and fingerprint hashes only).
- `GET /v1/audit/verify` checks the hash chain and the anchors: `{ok, chain_ok, first_bad_seq, anchors, anchor_problems}`.
- `POST /v1/assistants/{name}/chat` also accepts `write_mode: "dry_run"`. Graph inputs for meeting, email and presentation accept `dry_run: true`.
- Errors: a policy denial is `403 policy_denied`, with the rule in `details.rule`.

## One entry point, custom assistants, tools (M9)
See [ORCHESTRATION.md](ORCHESTRATION.md).
- `POST /v1/ask {message, conversation_id?, assistants?, write_mode?}` routes the request through the supervisor. It returns `{run_id, status: answered|needs_clarification|no_fit, reply, route, results}`. Without a key it returns 503 `missing_api_key` before anything is created.
- `GET /v1/routing/destinations` lists the assistants requests can be routed to.
- `GET|POST /v1/routing/corrections` lists or adds corrections (`{text, assistants, wrong}`); `DELETE /v1/routing/corrections/{id}` removes one.
- `GET|POST /v1/custom-assistants`, `GET|PUT|DELETE /v1/custom-assistants/{id}` (PUT needs `If-Match`), and `GET …/{id}/versions`. Custom assistants also work at `/v1/assistants/{name}/chat`.
- `GET /v1/tools?include_mcp=` returns every tool: built-in, plugin (with its trust state and digest) and MCP.
- `POST|DELETE /v1/tools/{plugin_name}/trust {digest?}` trusts or untrusts a plugin.
- `GET /v1/mcp/servers` shows server status; `POST /v1/mcp/servers/{name}/refresh` restarts a server and lists its tools.

## Workflows (M9)
See [WORKFLOWS.md](WORKFLOWS.md).
- `GET /v1/workflows/actions` returns the action catalogue with argument schemas.
- `POST /v1/workflows/validate {definition}` returns errors, warnings, steps, permissions and a Mermaid diagram.
- `POST /v1/workflows/draft {description, save}` turns a description into a definition; the result is unapproved.
- `GET|POST /v1/workflows`; `GET|PUT|DELETE /v1/workflows/{id or name}` (PUT is a new version, needs `If-Match` and requires approval again).
- `GET …/versions`, `GET …/versions/{n}`, `POST …/versions/{n}/restore`.
- `POST …/{id}/simulate {inputs}` is a dry run, executed now.
- `POST …/{id}/approve {version}` approves the current version for real runs.
- `POST …/{id}/run {inputs}` returns 202; 409 if the current version is not approved.
- `POST …/{id}/enable` and `…/disable` turn triggers on and off.
- `GET …/{id}/runs`.
- `GET /v1/workflow-runs/{run_id}` returns the run, every step (status, attempts, reversible, compensation) and the rollback report.
- `POST /v1/workflow-runs/{run_id}/resume {action, note?}` answers an approval step (a second answer gets 409); `POST /v1/workflow-runs/{run_id}/cancel` cancels the run.
- `GET /v1/workflows/pending` lists waiting approvals; `GET /v1/workflows/triggers` lists active triggers.

## Inspection, costs, crash reports, evaluation (M10)
See [OPERATIONS.md](OPERATIONS.md) and [EVALUATION.md](EVALUATION.md).
- `GET /v1/inspect/runs?kind=graph|job|run&status=&limit=` lists recent executions. `GET /v1/inspect/runs/{id}` returns nodes (timestamps, durations, safe inputs and outputs), model usage and cost, errors, retries, tool calls, approval decisions, job attempts, workflow steps and checkpoint status.
- `GET /v1/costs/report?start=&end=`, `GET /v1/costs/trends?days=`, `GET /v1/costs/forecast`; `POST /v1/costs/what-if {monthly_budget_usd, volume_factor, swap_model, to_model}`.
- `GET /v1/crash-reports` and `GET|DELETE /v1/crash-reports/{id}`. `POST /v1/crash-reports/{id}/upload` works only with opt-in and an HTTPS URL.
- `POST /v1/eval/llm {dataset, categories, repeats, label}` returns 202 (a job). `GET /v1/eval/llm/runs[/{id}]`.
- `GET /v1/eval/gate?baseline=&candidate=&alpha=&min_trials=&min_drop=` returns the verdict and the per-category tests.
- `POST /v1/eval/synthetic {workflow | assistant, run}` returns the generated cases and, when `run` is set, a job.
- `POST /v1/admin/shutdown` stops a server started by `lda serve` (token required).

## Versioning and deprecation plan
- The version is the first path segment (`/v1`, `/v2`). Every response carries `API-Version`.
- Versions are thin route layers over the **same services**. A new version changes representation, not behaviour or data.
  - Example: v2 returns `priority` as `{level, rank}` and `due` as `{utc, local}`, with list results as `{items, next_offset}`.
- Breaking changes happen only in a new version. Additive fields may appear in any version.
- Deprecation process:
  1. Add the old version to `api.deprecated_versions`. Its responses then carry `Deprecation: true` and `Link: <successor>; rel="successor-version"`.
  2. Choose a removal date in `api.sunset_dates` (for example `{"v1": "2027-06-30"}`). It is sent as an RFC 8594 `Sunset` HTTP-date. The date should be at least 180 days after step 1.
  3. Remove the routes only in a release after the sunset date, and record the removal in the changelog.
- v1 is currently **not** deprecated; v2 so far covers tasks only.
