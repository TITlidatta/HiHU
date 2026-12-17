# M1 plan: Foundation and Python core

**Risks**
- Secrets leak through logs or error messages (a provider SDK logs headers; a validation error echoes a value).
- Settings precedence that surprises users (an env var silently beating a runtime change, or the reverse).
- Runtime changes that leave the process half-configured.
- The data folder is moved (external drive) and absolute paths stored inside break.
- Observability that records user content verbatim.

**Assumptions**
- One user, one machine, one process (plus worker tasks in-process).
- The user can set environment variables or edit a YAML file.
- Time zone defaults to Asia/Kolkata (seed world), configurable.

**What the brief does not say (and what we decided)**
- Precedence order: see AD-05.
- Which settings are hot: see AD-06 (mechanical rule, tagged per field).
- Where observability lives and what it stores: AD-09.

**Done when**
- A typo in a setting yields an error naming the key, the source, and a "did you mean".
- A hot setting changes at runtime with no restart, persists across restart; a cold one is refused with a reason.
- Moving the data dir and pointing `LDA_DATA_DIR` at it works.
- Every observability record has ts, run_id, component, operation, status, duration (+cost/tokens when relevant); nested work shares a run id; no secrets/content in files (tested).
- Tests, ruff and mypy pass.
