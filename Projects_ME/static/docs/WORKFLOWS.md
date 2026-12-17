# Workflows

Workflows are routines you define once and the assistant runs for you, on demand or when something happens. A workflow is **data** (JSON or YAML), never code. Every version is kept, and nothing runs for real until you approve that exact version.

## Lifecycle

```
create / draft ─> validate ─> simulate (dry run) ─> approve version N ─> run / enable triggers
       ^                                                                   │
       └──────── edit = version N+1 (needs approval again) <───────────────┘
```

| Step | API | CLI |
|---|---|---|
| Describe a routine in words; get a validated draft | `POST /v1/workflows/draft {description}` | — |
| Check a definition: errors, warnings, steps, permissions, diagram | `POST /v1/workflows/validate` | `lda workflows validate FILE` |
| Create (version 1, unapproved) | `POST /v1/workflows` | `lda workflows import FILE` |
| Inspect | `GET /v1/workflows/{id or name}` | `lda workflows show NAME [--diagram]` |
| Simulate (dry run) | `POST /v1/workflows/{id}/simulate` | `lda workflows simulate NAME` |
| Approve the current version | `POST /v1/workflows/{id}/approve {version}` | `lda workflows approve NAME --version N` |
| Run now | `POST /v1/workflows/{id}/run` (202) | `lda workflows run NAME` |
| Turn triggers on or off | `POST /v1/workflows/{id}/enable` or `/disable` | — |
| Edit (a new version; triggers stop until it is approved) | `PUT /v1/workflows/{id}` with `If-Match` | `lda workflows import FILE` |
| History, one version, restore | `GET …/versions`, `GET …/versions/{n}`, `POST …/versions/{n}/restore` | `lda workflows versions NAME` |
| Watch a run and its rollback report | `GET /v1/workflow-runs/{run_id}` | — |
| Answer an approval step | `POST /v1/workflow-runs/{run_id}/resume {action: approve or reject}` | — |

**Natural-language drafts**
- The model writes a definition using only the real action catalogue.
- The definition is validated. If it has problems, the model gets one chance to repair it.
- It is saved **unapproved, with triggers off**. The reply includes the model's assumptions, the steps and the permissions.
- A draft that is still invalid after the repair is not saved.

## Definition

```yaml
name: weekly-review                 # unique; letters, digits, space, - _ .
description: Review open tasks every Friday
inputs:                             # optional
  days: {type: integer, default: 7} # string | number | integer | boolean | list | object | any
outputs:                            # optional: name -> expression
  count: "due.count"
on_failure: rollback                # rollback (default) | stop
timeout_seconds: 3600               # optional, whole run
triggers:
  - {type: schedule, rrule: "FREQ=WEEKLY;BYDAY=FR;BYHOUR=17;BYMINUTE=0"}
steps:
  - id: due_list
    type: action
    action: task.list
    args: {status: [open], due_before: "{{ add_days(today(), days) }}"}
    output: due
  - id: any
    type: if
    condition: "due.count > 0"
    then:
      - {id: ask, type: approval, message: "Write a review note for {{ due.count }} tasks?",
         timeout_minutes: 120, on_timeout: escalate, escalation_timeout_minutes: 600}
      - {id: note, type: action, action: note.create,
         args: {title: "Weekly review", body: "{{ due.count }} open tasks"}}
```

### Steps

Every step has a unique `id`. Any step can also take:
- `when`: an expression; the step is skipped if it is false;
- `on_error`: `fail` (default) or `continue`;
- `timeout_seconds`.

| type | Fields | Notes |
|---|---|---|
| `action` | `action`, `args` (templated), `output`, `retry {max_attempts, backoff_seconds, factor}`, `compensate {action, args}`, `no_compensation` | Runs one catalogue action (see below). |
| `assistant` | `assistant`, `message` (templated), `output`, `write_mode` (`propose` default, `auto`, `dry_run`), `retry` | Asks an assistant. Its own tool calls go through the policy engine as usual. With `propose`, any change it wants becomes an approval. |
| `approval` | `message`, `timeout_minutes`, `on_timeout` (`reject`, `approve`, `escalate`), `escalation_timeout_minutes`, `on_reject` (`rollback`, `stop`, `continue`), `output` | Pauses the run with LangGraph `interrupt()`. |
| `if` | `condition`, `then`, `else` | |
| `foreach` | `items` (an expression giving a list), `as` (default `item`), `steps`, `max_items` | `index` is available inside the loop. |
| `repeat` | `steps`, `until` (checked after each pass), `max_iterations` | Fails if `until` never becomes true. |
| `set` | `values {name: template}` | |
| `workflow` | `workflow` (name), `version`, `inputs`, `output` | Sub-workflow. A real run uses its **approved** version only. |
| `fail` | `message` | Stops the run as a failure, and rollback follows. |

### Expressions and templates

Expressions use a safe subset of Python:
- `and`, `or`, `not`; comparisons; `in`; arithmetic (no `**`); `x if c else y`; list and dict literals; indexing and slices;
- `a.b` reads the key `b` of the object `a`.

There are no method calls, lambdas, comprehensions or imports, and names starting with `_` are refused. The available functions are `len str int float bool round abs min max sum sorted lower upper strip startswith endswith contains split join default get keys now today add_days`.

Templates put expressions inside strings: `"Due {{ task.due_at }}"`. A string that is exactly one `{{ expr }}` keeps the value's type.

The variables available are:
- the inputs;
- each step's `output`;
- the loop variable and `index`;
- `trigger`: what started the run, for example `trigger.entity_id` or `trigger.path`;
- `run`: `id`, `workflow`, `version`, `dry_run`, `started_at`;
- `steps`: the status of each step id.

The validator catches undefined variables before the workflow ever runs.

### Actions

The full list with argument schemas is at `GET /v1/workflows/actions`.

| Action | Risk | Undo during rollback |
|---|---|---|
| `task.list`, `task.get`, `note.search`, `event.list`, `files.list`, `file.read`, `search.query`, `briefing.today` | read | — |
| `task.create` | low | moves the task to the recycle bin |
| `task.update` | high | restores the previous values of the changed fields |
| `task.complete`, `task.reopen` | high | the opposite action |
| `task.delete`, `task.undelete` | high / low | restore from, or move back to, the recycle bin |
| `note.create`, `note.delete`, `note.undelete` | low / high / low | as above |
| `event.create`, `event.delete`, `event.undelete` | low / high / low | as above |
| `memory.create`, `memory.forget` | low / high | `memory.create` is undone by forgetting; forgetting cannot be undone |
| `notification.show` | low | **cannot be undone** |
| `graph.start` (start a meeting, presentation or email run) | low | **cannot be undone** (cancel the run yourself) |
| `tool.<plugin>` (custom tools) | as declared | **cannot be undone** |
| `mcp.<server>.<tool>` | as configured | **cannot be undone** |

## How runs execute

- Each run is a LangGraph run (graph `workflow`) on the same durable runtime as the M7 graphs: a background job, with checkpoints in `assistant.db`, cancel, retry, and an inspectable history. A run **pins** the definition version it started with.
- **One step per superstep.** LangGraph checkpoints after every step. After a crash or restart, the run continues from the last finished step.
- Each side effect carries an idempotency key per step path (`wf:<run>:<step[i]/path>`), so a step cut off half-way is never done twice.
- **Policy.** Every action is decided by the M8 policy engine (actor `workflow:<name>`) before it runs:
  - a rule's `deny` fails the step;
  - `require_approval` pauses the run with `interrupt()` and shows a preview of the change;
  - after reading instruction-like content (`file.read`, `search.query`, a tool result), the run is tainted, and every later change needs approval.
- **Dry run.** Read actions run. Writes are previewed with a field-level diff and recorded as `previewed`. Approvals and assistant calls are simulated (no model call). Nothing is created, sent or changed.

  Custom or MCP tools declared read-only (risk `none`) do run in a dry run, so declare a tool read-only only if it really is.
- **Retries.** `retry` re-runs failed actions with backoff (capped by `workflows.max_retry_wait_seconds`). Errors that cannot heal (validation, permission, policy, budget) are not retried.
- **Limits.** `workflows.max_steps`, `max_loop_iterations` and `max_depth` (sub-workflows and trigger chains), and `timeout_seconds`.

### Failure and rollback

If a step fails (and its `on_error` is not `continue`), or an approval is rejected with `on_reject: rollback`, the completed operations are undone **newest first**, one per checkpoint. Each one is reported as:
- `compensated`: its undo ran;
- `compensation_failed`: the undo was refused by your rules or failed, with the reason;
- `irreversible`: there is no undo (a notification, a custom or MCP tool call, a started background run).

The run's result lists every completed operation and the rollback status: `complete`, `partial`, `nothing_to_undo`, or `disabled (on_failure: stop)`. A step's `compensate` replaces the default undo, and `no_compensation: true` skips it. **Cancelling** a run stops it without undoing anything.

### Approval steps

- A waiting approval appears in `GET /v1/workflows/pending` (and `/v1/graphs/pending`). Answer it with `POST /v1/workflow-runs/{run}/resume`. A second answer is refused (409).
- On timeout (checked by the approval sweep job), the run follows `on_timeout`:
  - `reject` or `approve`;
  - `escalate`: an `workflow_approval_escalated` alert is raised and the run waits again for `escalation_timeout_minutes`, then rejects.
- Every decision is audited (`workflow.approval`), and the run can be cancelled while it waits.

## Triggers

Triggers act only while the workflow is **enabled** and its **current version is approved**.

| Trigger | Fields | How it is detected |
|---|---|---|
| `schedule` | `rrule`, `interval_seconds` (≥ 60) or `at`, plus `timezone` | an M4 schedule `workflow:<id>:<n>` |
| `event` | `event` (glob: `task.created`, `event.*`, `alert.raised`, `approval.*`…), `filter` on event fields, `include_workflow_events` | subscriber on the M3 hook dispatcher (runs with the server) |
| `workflow_completed` | `workflow`, `outcome` (`succeeded`, `failed`, `any`) | the same subscriber, on `workflow.completed` |
| `file_changed` | `workspace`, `path`, `pattern`, `changes` (`created`, `modified`, `deleted`) | polling job (`workflows.poll_seconds`) |
| `inbox` | `workspace`, `path` (default `inbox`), `pattern` | polling job: new files only |
| `calendar` | `before_minutes`, `title` glob | polling job: occurrences starting soon |

Each trigger can pass `inputs` to the run. The run sees what started it in `trigger`.

**Exactly once.** Each firing has a dedup key, and the run is created in the same transaction as its marker. So a re-delivered event, a retried schedule job or an overlapping poll never starts a second run. The first poll of a folder only records a baseline.

**No loops.**
- Event triggers ignore changes made by workflows unless `include_workflow_events: true` is set.
- `workflow_completed` chains stop at `workflows.max_depth`.
- A workflow cannot trigger itself on completion.

Event triggers need the API server running, because the dispatcher runs inside it. Schedules and polling also run under `lda worker`.
