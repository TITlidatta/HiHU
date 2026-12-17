# M5 plan: LLM gateway and agents

**Risks**
- A missing or wrong key gives a confusing stack trace, or the request is half-stored.
- A provider outage turns every chat into an error. Or a fallback silently jumps to a model ten times the price.
- Retries in two layers (the SDK and ours) multiply the cost and hide what happened.
- Private text ends up in logs or usage tables. Identifiers such as emails and card numbers go to the provider needlessly.
- The model invents tool arguments, or names a tool that does not exist. Text inside a note tells the model to do something.
- An agent quietly moves a meeting with other people in it. An approved action runs twice.
- A long conversation grows until it is slow and expensive.
- A stopped stream keeps generating.
- Tests make real network calls or need a key.

**Assumptions**
- Anthropic is the only provider for now (user decision). The gateway is provider-neutral, so others can be added.
- Opus 5.5 is the default. Users can choose cheaper models in config.
- Users bring their own key in `.env` or the environment.

**Decisions** (AD-36 to AD-45)
- One gateway owns all retries and fallbacks. SDK retries are off.
- Expensive fallbacks are opt-in.
- Server-side refusal fallback is on where supported.
- Usage rows hold no text.
- Reversible per-run pseudonymization.
- A local manual tool loop; no hosted agent sessions.
- Strict tool schemas plus local pydantic validation.
- Risk-based write modes with an approvals table.
- Text-only conversation persistence with a background summary.
- Profile JSON file, plus memories with provenance and supersession.

**Done when**
- Gateway tests (FakeProvider) pass for:
  - retry then success; `Retry-After`
  - fallback after retries; not_found skips retries
  - auth and bad_request stop; exhausted attempts are listed
  - expensive fallback skipped unless allowed
  - missing key; budget
  - cost with cache and long-prompt prices; pricing overrides; server-side fallback billing
  - refusal; refusal-fallback flag
  - PII round trip, including tool inputs; secrets one-way
  - thinking blocks sent back unchanged
  - streaming restore, cancel and reset
  - SDK error normalisation; request shape (no thinking/temperature/tool_choice)
  - the real client blocked in tests
- Agent tests pass for:
  - subtasks; text-only persistence; invalid arguments and unknown tool recovery
  - max steps; refusal; max_tokens; missing key stores nothing
  - streaming events; cancel keeps the partial reply; PII through tools
  - approvals: auto, propose, apply, reject, expire, idempotent apply
  - memory provenance and supersession; forget needs approval; profile validation
  - free slots: hours, buffer, focus, caps, weekend, past
  - summaries
- API tests pass for every new route, and no response contains the key.
- A real `lda serve` without a key returns a clear 503, and profile, memories and approvals work. Logs and observability contain no private text.
- Migration 0004 goes up, down and up again on a real file.
- ruff and mypy are clean; the full suite passes.
