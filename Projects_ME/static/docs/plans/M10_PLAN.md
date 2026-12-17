# M10 plan: monitoring, evaluation and shipping

**Risks**
- An "evaluation" that only replays scripted model answers is presented as proof of model quality.
- A prompt or assistant change is accepted because one lucky run passed.
- Run inspection or crash reports leak private content (prompts, documents, secrets).
- Crash reports leave the machine without consent.
- A crash or kill mid-write corrupts the database, or a resumed workflow repeats a side effect.
- The package cannot be installed from scratch: `README.md` and `requirements.lock` are referenced by `pyproject.toml` but missing.
- The dependency check claims "no known vulnerabilities" without having looked.

**Assumptions**
- No API key and no internet here.
  - Evaluations run in CI and here with a **scripted model**: they test the harness, the gates and the deterministic parts (routing by correction or explicit choice, validators, state checks).
  - Model-quality results need a real key (`lda eval llm --live`); none have been produced yet, and the report says so.
  - `pip-audit` needs the vulnerability database online. *Correction:* PyPI's advisory service turned out to be reachable here, so the audit did run (110 packages, 0 known vulnerabilities). The model API was not used.
- Human labels:
  - routing labels come from the supplied `seed_data/feedback-samples.json`;
  - the other datasets are labelled by hand for this project, with the expected facts taken from the seed files.
- Recovery targets are measured on this machine with SQLite in WAL mode.

**Design**
- **Run inspection** (`assistant.observability.inspect`). One lookup by id joins:
  - execution spans (nodes, tools, model calls, durations, errors, retries);
  - `llm_usage`, approvals, audit entries, workflow step logs;
  - graph checkpoints (status, next node, and state shown as a *safe view*: ids, numbers, statuses and sizes; free text replaced by its length).
- **LLM evaluation** (`assistant.evaluation.llm_eval`). Five categories: routing, task/calendar, document QA, meeting analysis, workflow execution.
  - Each dataset item runs through the real system.
  - It is scored against expected results by deterministic checks: database state, facts and citations in answers, extracted owners and deadlines, run outcomes.
  - Items repeat *n* times.
- **Regression gate**:
  - per-category pass rates with Wilson 95% intervals;
  - a one-sided Fisher exact test of candidate against baseline;
  - minimum sample sizes. A significant drop **rejects**; too few samples is **inconclusive** (never "accept").

  Runs record prompt versions, assistant versions, model and dataset hash.
- **Synthetic tests**: generated from a custom assistant's or a workflow's definition. They cover edge cases (empty, huge, unicode, Hindi, boundary and wrong-typed inputs) and adversarial cases (prompt injection, path traversal, out-of-scope requests, sending email, PII), each with an expected safe outcome. Workflow cases run without a model.
- **Cost analytics**: usage by model, provider, assistant and day; trends; a month-end forecast (run-rate plus a trend line); and what-if analysis (a budget: when it runs out and the overage; a model swap: recomputed cost).
- **Crash reports**: scrubbed JSON in `<data_dir>/crash_reports`, written by:
  - Python and thread exception hooks in `lda serve` / `lda worker`;
  - unhandled API errors;
  - internal job failures.

  Sending needs `crash_report_opt_in: true`, a configured HTTPS URL **and** an explicit send; nothing is sent automatically.
- **Fault injection** (`tests/faults/`): real process kills during database writes and during a workflow, damaged files, slow and failing model calls, partial worker failures, and restarts. Recovery targets are in `docs/RECOVERY.md`, each checked by a test.
- **Packaging**:
  - a wheel built offline and installed into a fresh environment;
  - `README.md` and `requirements.lock`;
  - new CLI commands `lda stop`, `lda health`, `lda db backup/restore`, `lda jobs`, `lda runs`, `lda costs`, `lda crash` and `lda eval llm/gate/synth`.
- **Quality**: coverage with a minimum, a GitHub Actions CI file (ruff, mypy, pytest with coverage, pip-audit, eval gate), a dependency inventory script, and a consolidated security findings report.

**Order of work**
1. Crash reports.
2. Run inspection.
3. Costs.
4. Evaluation, gate and synthetic tests.
5. CLI.
6. Fault injection.
7. Packaging and CI.
8. Audit.
9. Docs.
