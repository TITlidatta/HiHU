# Consolidated security findings

Status as of 2026-12-16 (M10). This report builds on the M8 review ([SECURITY_REVIEW.md](SECURITY_REVIEW.md), which includes the M9 additions) and the threat model ([THREAT_MODEL.md](THREAT_MODEL.md)). It adds the dependency audit, secret scanning, static analysis and the M10 surfaces.

## Open findings

| # | Severity | Finding | Action |
|---|---|---|---|
| F-1 | **High** | `.env.example` contains what looks like a **real Anthropic API key and a real local token** instead of placeholders. `.gitignore` deliberately un-ignores this file (`!.env.example`), so the first commit would publish them. The repository has no commits yet. Found by `scripts/secret_scan.py`; `tests/security/test_no_committed_secrets.py` fails until it is fixed (by design). | Move the values to the git-ignored `.env`, put placeholders back in `.env.example`, and **rotate the key** in the Anthropic console if the file was shared or copied anywhere. The repository owner needs to do this; the file was not changed for them. |

## Closed or verified this milestone

| Area | Result | Evidence |
|---|---|---|
| Known vulnerabilities in dependencies | **0 known** in all 110 pinned packages (26 runtime, 8 development, 76 transitive); none skipped | `pip-audit -r requirements.lock` on 2026-12-16 ([DEPENDENCIES.md](DEPENDENCIES.md)); CI runs it on every push |
| Dependency pinning | Direct dependencies pinned exactly; the full transitive set in `requirements.lock`, identical to the tested environment (110 = 110) | `uv pip compile` compared with `uv pip freeze` |
| Licences | Declared for every package | DEPENDENCIES.md |
| Secrets in code and tests | None outside the open F-1. Test fixtures use marked fake keys | `scripts/secret_scan.py` (CI), tests |
| Static analysis | Ruff with the bandit rules (`S`) on all source. 16 suppressions, each justified inline: running configured local programs (S603: OCR, image command, plugins, MCP), SQL built from schema names, not input (S608), the loopback mapping in `lda stop` (S104), and best-effort cleanup (S110, S112) | `ruff check src tests` |
| Types | `mypy src` clean (152 files) | CI |
| Package contents | The wheel holds code, datasets and migrations only: no `.env`, databases, keys or tests | Inspected `dist/*.whl` |
| Crash reports | Local only; scrubbed of secrets and personal identifiers; no local variables or source; sending needs opt-in, an HTTPS URL and an explicit command | `tests/quality/test_crash_inspect_costs.py` |
| Run inspection | Node inputs and outputs are a safe view (free text replaced by its length), checked against a planted salary figure; ids are validated | same file |
| Evaluation | Every item runs in a throw-away sandbox; your data is never read or changed | `test_items_run_in_a_sandbox_never_on_user_data` |
| Shutdown endpoint | `POST /v1/admin/shutdown` needs the token, is available only under `lda serve`, and is loopback-bound like the rest of the API | `test_serve_health_and_stop_a_real_server` |

## Security posture (summary)

- **Network.** The API listens on loopback only (refusing other addresses unless explicitly allowed), behind one bearer token with a rate limit. Webhooks go to loopback only. The only outbound traffic is model calls to Anthropic (and explicitly configured MCP servers, which are local processes). There is no telemetry.
- **Data.** Everything is in local SQLite, protected by the workspace boundary and per-workspace sensitivity ceilings. Content is pseudonymised before it reaches a model. There is a verified erasure and an export without secrets.
- **Actions.** One policy engine decides every action by every actor: assistants, custom assistants, workflows, plugins, MCP. There are locked rules (never send; no self-editing of policy), approvals with previews, a dry run, a taint after injected content, and a tamper-evident audit trail with external anchors.
- **Extensibility.** Plugins and MCP servers run only when trusted or configured, with no secrets in their environment, always audited, and with approvals by risk.

## Remaining risks (accepted, documented)

| Risk | Severity | Where it is discussed |
|---|---|---|
| Injection detection is pattern-based | Medium | SECURITY_REVIEW.md: mitigated by taint, approvals and the absence of any send capability |
| Person names are pseudonymised only when known | Medium | DATA_PRIVACY.md |
| No real-model evaluation results yet | Medium | EVALUATION.md: the harness and gate are tested; quality needs a key |
| Plugins and MCP servers are process-isolated, not OS-sandboxed | Medium | ORCHESTRATION.md |
| Same-user malware can read `.env` and the database | Out of scope | THREAT_MODEL.md: use OS account separation and disk encryption |
| Audit anchors share the data directory | Low | Keep a copy of `audit-anchors.jsonl` or exports elsewhere |
| Security counters are in memory between flushes | Low | SECURITY_REVIEW.md |

## How to repeat this review

```bash
python scripts/secret_scan.py                 # secrets in committed files
python scripts/dependency_report.py --audit   # pip-audit and inventory -> docs/DEPENDENCIES.md
ruff check src tests && mypy src              # static analysis, types
pytest tests/security tests/safety tests/faults
lda audit verify                              # on a live data directory
```
