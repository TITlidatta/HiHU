# Configuration

## Where settings come from (later wins)
1. Built-in defaults. Print them with `lda config defaults`.
2. `config.yaml` in the data directory, or the file named by `LDA_CONFIG_FILE`.
3. `.env`: in the current directory, or the file named by `LDA_ENV_FILE`.
4. Process environment: `LDA_<SECTION>__<FIELD>`, for example `LDA_API__RATE_LIMIT_PER_MINUTE=120`. Values are parsed as JSON when possible.
5. Runtime overrides (`runtime_overrides.json` in the data directory), written by `lda config set` or `PATCH /v1/config`. Remove them with `lda config clear-overrides`.

To see which source set each value, run `lda config validate`.

## Data directory
- `LDA_DATA_DIR`. The default is `%LOCALAPPDATA%\LocalDesktopAssistant` on Windows, `~/Library/Application Support/LocalDesktopAssistant` on macOS, or `$XDG_DATA_HOME/local-desktop-assistant` (default `~/.local/share`) on Linux.
- Everything the assistant stores is under it: the database, `checkpoints.db`, observability, logs, uploads, artifacts, backups, exports and trash.
- Nothing stores an absolute path into it, so you can move the folder and point `LDA_DATA_DIR` at the new place.

## Secrets
- `ANTHROPIC_API_KEY` and `LDA_API_TOKEN` are read **only** from the environment or `.env`.
- A config file that contains a secret is rejected.
- Secrets are never written to the database, logs, observability or API responses. `config show` and `GET /v1/config` report them only as set or missing.
- A missing key gives a clear error when a model is needed. Everything that does not need a model still works.

## Validation
- Unknown keys are errors, with a "did you mean" suggestion (`servr` → `server`).
- Type and range errors name the field and the source that set it.
- The server will not start on an invalid configuration.

## Hot reload vs restart
- A setting is **hot** if it is read at the moment of use. It takes effect after `POST /v1/config/reload` or `lda config set`.
- A setting is **cold** if it binds a resource at start-up. The reload response lists cold changes under `pending_restart`.

| Cold (restart needed) | Hot (everything else) |
|---|---|
| `data_dir`, `environment`, `server.*`, `database.filename`, `jobs.worker_concurrency`, `knowledge.embedding_backend`, `knowledge.embedding_dim` | log level, rate limits, retention, LLM model/fallback/budget, workspaces, safety thresholds… |

## Workspaces

```yaml
workspaces:
  - name: work                    # letters, digits, _ and -
    path: "D:/Work"
    mode: read_write              # or read_only
    max_sensitivity: confidential # public < internal < confidential < restricted
    exclude: ["**/private/**"]    # glob patterns, invisible to the assistant
    include_hidden: false         # dot-files are invisible by default
    default_sensitivity: internal # level of a document no rule or marker classifies
    sensitivity_rules:            # highest matching level wins; documents above
      - {pattern: "client/**", level: confidential}   # max_sensitivity are never indexed
      - {pattern: "personal/**", level: restricted}
```

Changing workspaces is hot. Tightening a boundary takes effect on the very next request.

## Main sections
- `server`: host, port, allow_non_loopback.
- `api`: rate limit and burst, request/upload size limits, idempotency TTL, deprecated_versions, sunset_dates.
- `database`: filename, busy_timeout_ms.
- `retention`: day counts per kind of data; 0 means keep forever. See [OPEN_QUESTIONS.md](OPEN_QUESTIONS.md) OQ-05 for the defaults.
- `jobs`: work-limiter pools, retry and backoff, leases and heartbeats, per-job timeout, missed-run grace, daily briefing time and on/off, upload expiry, SSE keepalive. See [JOBS.md](JOBS.md).
- `llm`: default_model (`claude-opus-5-5`), fallback_order, retry, expensive_switch_ratio, allow_expensive_fallback, default_effort, max_output_tokens, server_refusal_fallback, monthly_budget_usd, redact_pii_outbound, context_max_messages, context_summary_trigger, agent_max_steps, interactive_wait_seconds, model_pricing. See [LLM.md](LLM.md).
- `knowledge`: embedding_backend (`hashing` | `fastembed`, restart) and embedding_dim; chunk_size, chunk_overlap; keyword_weight, semantic_weight, rrf_k, candidate_pool, top_k, max_chunks_per_document; context_max_chars; max_context_sensitivity (cap for anything sent to a model, default confidential); min_evidence_score; near_duplicate_similarity; rescan_interval_minutes (0 = off); max_documents_per_run; max_file_bytes; ocr_enabled, ocr_command, ocr_args (`{image}` placeholder; no shell), ocr_timeout_seconds. See [RETRIEVAL.md](RETRIEVAL.md).
- `graphs` (M7): recursion_limit, max_parallel_workers, node_max_attempts, retry_initial_seconds, worker_retry_rounds, run_timeout_seconds, interrupt_timeout_hours (approval timeout, 72), retention_days (runs and checkpoints, 90), meeting_segment_utterances, meeting_require_approval (default true), max_revisions (critique loops, 2). See [GRAPHS.md](GRAPHS.md).
- `presentation` (M7): brand_dir (`workspace:folder` or a path), image_provider (`none` | `command`), image_command (argv with `{prompt}` and `{output}`; no shell), image_timeout_seconds, require_review, max_slides.
- `memory` (M7): auto_extract, min_confidence, stale_after_days, extracted_retention_days (0 = keep), multi_valued_predicates. See [MEMORY.md](MEMORY.md).
- `safety` (M8; see [SECURITY_REVIEW.md](SECURITY_REVIEW.md)):
  - `policy_file`: a YAML rules file, absolute or relative to the data dir. Invalid or missing means fail closed.
  - `agent_write_mode`: `auto` | `propose` | `apply` | `dry_run`.
  - `taint_requires_approval` (true).
  - `daily_spend_limit_usd` (0 = off; enforced).
  - `spend_alert_daily_usd` (5) and `spend_spike_factor` (3).
  - `file_access_alert_per_hour` (500), `access_denied_alert_count` (10) and `policy_violation_alert_count` (5).
  - `alert_check_minutes` (5) and `audit_anchor_minutes` (60).
  - `pii_names`: extra person names to pseudonymise.
  - `approval_timeout_minutes`.

  Example rules file:
  ```yaml
  version: 1
  rules:
    - id: no-calendar-cancel
      match: {assistant: "agent:*", action: event.cancel}
      effect: deny            # allow | require_approval | deny
      reason: Assistants may not cancel meetings.
    - id: confirm-memories
      match: {action: "memory.*", writes: true}
      effect: require_approval
  ```
  Match fields: `assistant`, `action` and `resource` (globs), plus `risk`, `min_sensitivity`, `writes`, `external` and `tainted`.
- `routing` (M9; see [ORCHESTRATION.md](ORCHESTRATION.md)):
  - `min_confidence` (0.55): below it the supervisor asks a question instead.
  - `correction_similarity` (0.6): how close a request must be to a stored correction to reuse it.
  - `max_examples` (20), `max_parallel` (3), `max_handoffs` (2).
- `workflows` (M9; see [WORKFLOWS.md](WORKFLOWS.md)):
  - `max_steps` (500), `max_loop_iterations` (100), `max_depth` (5: sub-workflows and trigger chains).
  - `default_step_timeout_seconds` (300), `default_approval_timeout_minutes` (1440).
  - `max_retry_wait_seconds` (30), `poll_seconds` (60: file, inbox and calendar triggers).
- `tools` (M9):
  - `plugins_enabled` (true: custom tools in `<data_dir>/plugins`), `timeout_seconds` (30), `max_output_bytes` (200000).
  - `mcp_servers`: a list of `{name, command, cwd, env, enabled, tools, risk, read_only_tools, timeout_seconds}`. Local stdio servers only; an `env` value equal to one of the assistant's secrets is refused.
- `observability`:
  - `enabled`.
  - `crash_report_opt_in` (off by default).
  - `crash_report_url` (HTTPS only): with opt-in, `lda crash send ID` posts one report there; nothing is ever sent automatically.
  - `crash_reports_keep` (200).
