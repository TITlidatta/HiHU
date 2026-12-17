# Threat model

Scope: the local desktop assistant as built through M8. It is one person's assistant on one machine: a local API on loopback, SQLite, workspace folders, and model calls to Anthropic with the user's own key.

## What we protect

| Asset | Where it lives | Why it matters |
|---|---|---|
| Personal records: tasks, notes, events, conversations, memories, meetings, drafts | `assistant.db` (+ backups, exports) | Private; some is sensitive (health, money, family) |
| Workspace files | Folders the user configured | Only those folders may be touched; anything outside them is out of bounds |
| Secrets: Anthropic API key, local API token | Environment or `.env` | Billing and full control of the assistant |
| The audit trail | `audit_log` + `audit-anchors.jsonl` | The record of what was done and why |
| The user's intent | Approvals, policy rules | Nothing the user did not approve may happen |
| Money | Model spend | Runaway loops or abuse cost real money |

## Trust boundaries

1. **User ↔ local API.** Bearer token, loopback only by default; a non-loopback bind needs an explicit setting.
2. **Assistant ↔ model provider.** The only data that leaves the machine. It passes through one gateway, which pseudonymises PII and scrubs secrets.
3. **Assistant ↔ the user's content.** Documents, emails, transcripts, web clips and tool results are **untrusted data**. Someone other than the user may have written them.
4. **Assistant ↔ file system.** The workspace guard resolves every path. Symlinks, `..`, absolute paths, junctions and hidden files are refused or confined.
5. **Model ↔ actions.** The model *proposes* tool calls; the policy engine *decides*.

## Attackers and attack surfaces

| # | Threat | Surface | Mitigation | Residual risk |
|---|---|---|---|---|
| T1 | **Prompt injection** in a document, email, transcript, web clip or tool result makes the assistant act | Retrieval, agent tool results, meeting/email/presentation inputs | Detector screens every tool result and graph input (multilingual patterns, hidden-HTML removal). Flagged text is labelled for the model, and the run is **tainted**: every change after that needs the user's approval, whatever the write mode (`builtin.taint`). System prompts say content is data. Email can never be sent (`builtin.never-send`, no send code) | Pattern detection misses novel phrasings. The taint still covers anything flagged, and unflagged text can only reach actions the mode and rules allow |
| T2 | A model (confused or injected) calls a tool it shouldn't, or on the wrong target | Agent tool loop, graph nodes | Every call passes the 10-step policy check (identify → workspace → sensitivity → spending → rules → approval → record → execute). Risky changes need approval in `auto` mode. Approvals are re-checked when applied | A low-risk change the user's rules allow can still be wrong. It is reversible (history, recycle bin) |
| T3 | Path traversal / reading outside the workspace | File tools, graph inputs, knowledge sources, erasure `delete_file` | `WorkspaceGuard.resolve` everywhere; a generic "not found or not permitted" message; denied attempts are counted and alerted | — |
| T4 | Sensitive content sent to the model | Context building | Per-workspace sensitivity ceilings, `knowledge.max_context_sensitivity` cap for external calls, PII pseudonymised per conversation | Detection of names is limited to known names (see DATA_PRIVACY) |
| T5 | Secrets leak (key, token) | Logs, errors, exports, model requests, crash reports | Secrets registry scrubs all log/observability output; keys are read on use and never stored; `.env` is never exported; secrets in outbound text become `[[SECRET]]` | — |
| T6 | Stolen or guessed local token | Local API | Constant-time compare, rate limit, failed logins counted → `access_denied` alert | Another process running as the same OS user can read `.env` (out of scope: same-user malware) |
| T7 | Runaway spend | Loops, graph fan-out, abuse | Monthly budget and daily limit enforced as policy (`builtin.spending`) before model calls and graph starts; step limits; spend and spike alerts | Provider-side pricing changes |
| T8 | Duplicate side effects | Retries, double clicks, resumed graphs | Idempotency keys, compare-and-set resume, dedup keys, upserts by stable key | — |
| T9 | Tampering with history | `audit_log` | Hash chain + external anchors file + anchors in every export; `lda audit verify` | Someone who rewrites **both** the database and the anchors file (and every export) can forge history |
| T10 | Rule tampering by an assistant | Policy | Locked rule `builtin.no-policy-self-edit`; no tool changes settings or rules; an invalid rules file **fails closed** | — |
| T11 | Data not really deleted | Backups, FTS, WAL, free pages, logs, exports, checkpoints | Verified erasure (see DATA_PRIVACY): `secure_delete`, FTS optimize, WAL checkpoint, VACUUM, backup rewrite, log scrub, byte-level verification, receipt | OS-level copies (file-system snapshots, cloud sync of the data dir, swap) are outside the app's reach |
| T12 | Unusual behaviour goes unnoticed | — | Alerts: spend (daily, spike), unusual file access per actor, refused access, repeated policy violations; feed event and audit entry for each | Counters are in memory between flushes (lost on a crash, at most one check interval) |
| T13 | A **custom tool** (plugin) does more than it says, or is swapped for another program after review (M9) | `<data_dir>/plugins` | Nothing runs until the user trusts it, and trust is pinned to the SHA-256 of every file in its folder, checked again before each run. No shell; a scrubbed environment without keys, token or `LDA_*`; a timeout and an output cap. Calls go through the policy engine, are always audited, need approval by risk, and their results are screened for injection | A trusted plugin runs with the user's OS permissions: process isolation, not an OS sandbox |
| T14 | An **MCP server** exfiltrates data or steers the assistant (M9) | `tools.mcp_servers` | Only configured local stdio servers start. They get no assistant secrets (a configured secret is refused); default risk is high, so calls need approval in `auto` mode; every call is audited. Server-to-client requests (sampling, elicitation, roots) are refused; results are screened like any tool output | Data passed to a tool (its arguments) reaches that local program by design |
| T15 | A **workflow** loops forever, re-triggers itself, or runs something the user never approved (M9) | Definitions, triggers | Static validation; step, loop and depth limits; workflow-made events do not trigger by default; completion chains are depth-limited; a run fires only for an enabled workflow whose **current version is approved**; an edit needs approval again; each firing is deduplicated (exactly once) | A user can still approve a badly designed workflow: simulation and the permissions list are there to catch it |
| T16 | A routing mistake, or a misleading **natural-language draft**, performs an unintended action (M9) | `/v1/ask`, `/v1/workflows/draft` | The supervisor never acts itself; routed assistants run under their normal policy and approvals. Drafts are validated, saved unapproved with triggers off, and shown with their steps and permissions; a dry run is available before approval | — |

## Out of scope
- Malware running as the same OS user (it can read the data directory and `.env` directly).
- A compromised model provider.
- Multi-user scenarios: there is one user and one token, with no accounts or roles by design.
- Physical theft of an unencrypted disk. Use OS disk encryption.
