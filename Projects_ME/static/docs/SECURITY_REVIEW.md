# Security review (M8)

Reviewed: 2026-12-16, after M8. Companion documents: [THREAT_MODEL.md](THREAT_MODEL.md) (threats and mitigations) and [DATA_PRIVACY.md](DATA_PRIVACY.md) (data flows, export, erasure).

## Summary
Every action an assistant, workflow or approval takes goes through one policy engine (`assistant.safety.policy`).
- Content from documents, email, transcripts and tool results is treated as data.
- Instruction-like content taints the run, so the user must approve every change after it.
- Email can never be sent.
- History is tamper-evident, and deletion is verified.

The main remaining risks are listed at the end.

## Controls

### 1. Policy engine: before every action
Ten steps, recorded as `checks` on each decision:

| Step | Check | Fails as |
|---|---|---|
| 1 | Identify the actor (`agent:<name>`, `graph:<name>`, `approval:<name>`, `job:<kind>`, `user`) | `builtin.identify` |
| 2 | Identify the action (`domain.verb`) | `builtin.identify` |
| 3 | Identify the target (`Resource`) | — |
| 4 | Workspace permissions, through the same `WorkspaceGuard` as file tools | `builtin.workspace` |
| 5 | Sensitivity against the workspace ceiling, and against the model cap when the action is external | `builtin.sensitivity` |
| 6 | Spending: monthly budget and daily limit | `builtin.spending` |
| 7 | Rules: locked rules, then the user's rules file (first match wins), then the defaults | the rule id |
| 8 | Approval needed? (rule effect, taint, write mode, risk) | `require_approval` |
| 9 | Record: an observability event always; an audit entry for every write, external call, denial and preview | — |
| 10 | Execute only if allowed. `dry_run` mode returns a preview instead | — |

**Where it is called:**
- **Agent tools:** every call (`AgentRunner._call_tool`), and again when an approval is applied (`ApprovalService.apply`, where a deny wins).
- **Graphs:** meeting task creation, memory facts, email draft save (`email_draft.create`), presentation image generation and artifact write, and graph start/replay/branch (`graph.*`, spends).
- **Data erasure:** `data.erase`, so the user's rules can forbid it.

**Locked rules** (no file can override them):
- `builtin.never-send`: denies `email.send`, `message.send`, `*.send_email` and `*.send`.
- `builtin.no-policy-self-edit`: assistants and graphs cannot touch `policy.*` or `safety.*`.

**Rules file** (`safety.policy_file`, YAML):
- It is reloaded when it changes.
- If it is invalid or missing, the engine **fails closed**: writes and external calls are denied, reads still work.
- Ids must be unique, and the `builtin.` prefix is reserved.

**Defaults:**
- Reads are allowed.
- A tainted run needs approval for every change, except inert drafts.
- `apply` mode allows writes; `propose` mode makes every write an approval.
- In `auto` mode, high-risk changes need approval and low-risk ones run.
- `dry_run` mode previews every write.

### 2. Prompt-injection defence
- The detector (`knowledge.injection`) covers:
  - "ignore/disregard instructions", role headers, "you are now", "note to the AI";
  - exfiltration phrasing, and pre-approved payment claims;
  - imperatives addressed to an AI ("AI assistant, create …");
  - Hindi and Chinese variants.
- Hidden HTML is stripped when documents are extracted.
- **What gets screened:** every agent tool result, meeting transcripts (per utterance), email threads (per message) and presentation source documents.
- **When something is flagged:**
  1. a SECURITY NOTE is prepended for the model;
  2. the run is tainted, so every change needs approval;
  3. the `injection_flagged` counter goes up.
- **Graphs:**
  - The meeting graph sends the user to `confirm_tasks` even when `auto_approve` is set, with the flagged utterances listed.
  - Email drafts are inert (never sent), so they don't need the taint approval.

### 3. Human approval and dry run
- **Agents:** an approval stores the call and the policy decision, plus a **preview**:
  - action, target and a field-level diff (`from` → `to`);
  - required permissions and expected side effects (history, search and briefing, hooks, attendees).
- **Graphs:**
  - A `require_approval` decision pauses the run with `interrupt({"type": "policy_approval", ...})` and is answered through `resume`.
  - The pause is checkpointed, so it survives restarts.
- **Dry run:**
  - Agents: `write_mode: dry_run`.
  - Graphs: `dry_run: true` saves nothing (no tasks, meeting, draft, artifact or memory) and returns the previews.
  - `POST /v1/safety/preview` previews a single tool call.

### 4. Audit trail with tamper protection
- `audit_log` is a SHA-256 hash chain. Its head is appended to `audit-anchors.jsonl`:
  - hourly, by the security loop;
  - during daily maintenance;
  - after every export and erasure;
  - and inside every export manifest.
- `GET /v1/audit/verify` and `lda audit verify` detect an edited entry (the chain breaks), a consistently rewritten chain (an anchor mismatch) and a cut-off tail (an anchor points past the end).

### 5. PII
Reversible, consistent pseudonymisation per conversation (`pii_vault`), including known person names. Details in DATA_PRIVACY.md.

### 6. Alerts
`SecurityMonitor` raises an alert once per window, recorded as an audit entry, a feed/outbox event and an observability event:

| Alert | Trigger | Setting |
|---|---|---|
| `llm_spend_daily` | Today's spend is above the alert level | `spend_alert_daily_usd` |
| `llm_spend_spike` | Today's spend is more than *factor* × the 7-day average | `spend_spike_factor` |
| `file_access_unusual` | One actor touched more than *N* files in an hour (indexing jobs excluded) | `file_access_alert_per_hour` |
| `access_denied` | Paths refused outside the workspace plus failed API logins reach *N* in an hour | `access_denied_alert_count` |
| `policy_violations` | One actor was denied *N* times in an hour | `policy_violation_alert_count` |

API: `GET /v1/alerts`, `POST /v1/alerts/{id}/ack`, `POST /v1/alerts/check`.

### 7. Data export and verified deletion
See DATA_PRIVACY.md.

## How this was checked
- **Automated:** `tests/safety/` (60 tests: policy 24, agent integration 5, monitor + audit 11, data rights 11, API + CLI 9) and `tests/graphs/test_safety_graphs.py` (7). Every model call is scripted; no test needs a key or the network.
- **Live:** `lda serve` on a fresh data dir:
  - send refused (`builtin.never-send`) and path escape refused;
  - a preview showed the diff without changing anything;
  - the export job's download had no `.env` inside;
  - the erasure verified and dropped the older export that contained the item;
  - 12 bad logins raised `access_denied`;
  - the audit trail verified, and requests without the token got 401;
  - a byte scan of the whole data dir found neither the erased text nor the token.
- **Migration 0007:** up, down and up again on a real data dir, with a backup each way.

## Bugs found and fixed during this review
1. **History sent unredacted.** Earlier assistant turns went back to the model with real names restored, so pseudonymisation only covered the newest turn. Fixed in `LLMGateway._redact_message`: assistant text from history is redacted, and the model's own current-run blocks are left exactly as produced.
2. **Erasure could never verify.** The raw byte scan matched the item's ids in `audit_log`, where they are kept by design. The raw scan now looks for content fingerprints only; ids are still checked in every other table, in backups and in files.

## M9 additions (multi-agent and workflows)
- **Every new actor uses the same engine.** The supervisor's assistants (`agent:<name>`), custom assistants (with an actor scope), workflows (`workflow:<name>`) and custom or MCP tools all go through `PolicyEngine.decide`. No new path bypasses it.
- **Custom assistants** can only narrow the rules: workspaces, write access `none`/`propose`, an own budget and a step limit. Tested: out-of-scope workspaces get the generic denial; `propose` turns writes into approvals even in `apply` mode; the budget stops model calls.
- **Plugins**:
  - hash-pinned explicit trust, re-checked before each run;
  - argv without a shell, own folder, scrubbed environment (tested: no `ANTHROPIC_*` or `LDA_*` reaches the program), timeout, output cap;
  - always audited.
- **MCP**:
  - configured local servers only; no assistant secrets (a secret configured in `env` is refused);
  - server-to-client requests refused (tested: a server's sampling request gets "Method not supported");
  - default risk high; always audited.
- **Workflows**:
  - real runs only for the approved current version, and every edit needs approval again;
  - the expression evaluator is an AST whitelist (tested against imports, dunders, lambdas, comprehensions, method calls and `**`);
  - limits on steps, loops and depth;
  - trigger firings deduplicated, and loop guards;
  - rollback reports `irreversible` honestly;
  - injection in read content taints the run (tested).
- **Live check** (`lda serve` on a fresh data dir):
  - a trusted plugin and the MCP server listed and called inside a workflow;
  - a run refused before approval (409), simulated, approved, paused for approval, a second answer refused (409), then succeeded;
  - a failed run compensated its task and reported its notification as irreversible;
  - an event trigger fired once through the real dispatcher;
  - `/v1/ask` and `/v1/workflows/draft` returned 503 `missing_api_key` without a key;
  - the audit chain verified;
  - a scan of the data dir found no token.

## Remaining risks and limitations
| Risk | Severity | Note |
|---|---|---|
| Injection detection is pattern-based | Medium | Novel phrasing can pass. Mitigated by approvals for risky changes, no send capability, a read-only docs assistant and sensitivity caps. A model-based classifier could be added later |
| Name detection covers only known names | Medium | Names never seen in the profile, memory or `safety.pii_names` reach the model. Emails, phones and IDs are covered by pattern |
| Audit anchors live in the same data dir | Low | Rewriting both files forges history. Keep exports (they carry the head) or copy `audit-anchors.jsonl` elsewhere |
| Security counters are in memory between flushes | Low | A crash loses at most one check interval of counts |
| Copies outside the app (snapshots, sync, swap) | Low | Documented. Use disk encryption and keep the data dir out of synced folders |
| No live-model verification | Medium | All model behaviour, including resistance to real injections, is tested with scripted replies only |
| Same-user malware | Out of scope | It can read `.env` and the database directly |
| Trusted plugins and MCP servers are not OS-sandboxed (M9) | Medium | They run as the user, with a scrubbed environment. Trust them like any program you install; prefer `risk: high` (approval per call) |
| Read-only tools run during workflow dry runs (M9) | Low | A plugin or MCP tool declared `none` risk runs in a simulation; declare a tool read-only only if it is |
| Event triggers need the API server running (M9) | Low | Schedules and polling also run under `lda worker`; event triggers are delivered by the dispatcher inside the server |
| Routing quality depends on the model (M9) | Medium | Only tested with a scripted router; corrections and the explicit `@assistant` give the user control |
