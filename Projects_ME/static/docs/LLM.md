# LLM gateway

Every model call goes through `assistant.llm.gateway.LLMGateway`. No other module imports the provider SDK. The gateway is reached through `Container.llm`.

## What leaves the machine
Only the model request itself goes out, to the Anthropic API. That request holds the system prompt, conversation context and tool definitions. Personal identifiers are replaced with placeholders first (see below).

Nothing else goes out:
- no telemetry
- no conversation storage at the provider
- no hosted agent sessions

Conversation history stays in the local SQLite database. Agents run a local tool loop (see [AGENTS.md](AGENTS.md)).

## API key
- The key is read from `ANTHROPIC_API_KEY`, either in the environment or in `.env` next to where you start the assistant.
- It is never written to the config file or the database, never logged, and never returned by any endpoint. `GET /v1/llm/status` only says `api_key_configured: true/false`.
- With no key, every model call fails before anything is sent. The error is `503 missing_api_key`, and its message says where to put the key. Nothing is stored for that request: no conversation and no message.
- The key is read on every call, so adding it to settings with hot reload takes effect without a restart.

## Models and prices
Defaults:
- Model: `llm.default_model = claude-opus-5-5`.
- Fallbacks: `llm.fallback_order = [claude-sonnet-5-5, claude-haiku-5-5]`.

Built-in prices, in USD per million tokens (input / output, cache read):

| Model | Tier | Input | Output | Cache read |
|---|---|---|---|---|
| claude-fable-5-2 | 4 | 8.00 | 40.00 | 0.20 |
| claude-opus-5-5 | 3 | 4.00 | 20.00 | 0.20 |
| claude-opus-5 | 3 | 5.00 | 25.00 | 0.50 |
| claude-sonnet-5-5 | 2 | 2.00 | 10.00 | 0.10 |
| claude-sonnet-5 | 2 | 2.00 | 10.00 | 0.20 |
| claude-haiku-5-5 | 1 | 0.10 (0.50 above 100K prompt tokens) | 0.50 (2.50) | 0.01 |
| claude-haiku-4-5 | 1 | 1.00 | 5.00 | 0.10 |

Cache writes are priced at 1.25× input.

Prices change. Override them, or add a model, without a code change:

```yaml
llm:
  model_pricing:
    claude-opus-5-5: {input_per_mtok: 4.0, output_per_mtok: 20.0, cache_read_per_mtok: 0.2}
```

`GET /v1/llm/models` shows the prices in effect.

## Request shape (Anthropic)
- `cache_control: {type: ephemeral}` is set on every request. This automatic prompt caching reuses the stable prefix: tools, then system, then earlier turns.
- Effort is sent as `output_config.effort`. The default is `llm.default_effort = medium`. Conversation summaries use `low`.
- **Not sent**, because current models reject them:
  - `thinking`: adaptive thinking is the default, and disabling it is an error on Opus 5.5.
  - `temperature`.
  - Forced `tool_choice`.
- Tools are sent with `strict: true`, and their JSON schemas are flattened (no `$ref`, `additionalProperties: false`). Arguments are still validated locally with pydantic before any tool runs.
- Inside one agent run, each assistant turn is sent back exactly as returned, thinking blocks included, and the history is append-only. Between runs, only plain-text turns are kept.

## Retries and fallbacks
For each candidate model, in order: the requested model, then `fallback_order`.

| Error kind | What happens |
|---|---|
| `timeout`, `connection`, `rate_limit`, `overloaded`, `server_error` | Retry up to `llm.retry.max_attempts_per_model` times. Backoff starts at `initial_backoff_seconds`, multiplies by `backoff_multiplier` and is capped at `max_backoff_seconds`. `Retry-After` is honoured. Then the next model. |
| `not_found` (model not available to this account) | Next model, without retrying |
| `auth`, `permission` | Stop: `502 llm_auth_failed`. Another model would fail the same way. |
| `bad_request`, `too_large` | Stop: `llm_bad_request` / `llm_too_large` |
| All candidates used up | `503 llm_fallbacks_exhausted`; `details.attempts` lists every attempt and why it failed |

- The SDK's own retries are off (`max_retries=0`), so each attempt is counted and logged exactly once.
- **Expensive fallbacks need permission.** A fallback is skipped (recorded as `needs_permission`) when it is a higher tier than the requested model, or its blended price is at least `llm.expensive_switch_ratio` times higher (default 2×).
  - Allow it per request with `allow_expensive_fallback=True`, or globally with `llm.allow_expensive_fallback`.
  - The built-in order only steps down, so this matters when you request a cheap model.
- **Refusals** (`stop_reason: refusal`) are returned, not retried by us. On models that support it (Opus 5.5, Opus 5, Sonnet 5.5, Fable 5.2), the gateway asks the API for its server-side refusal fallback (beta `server-side-fallback-2026-07-01`, `fallbacks: "default"`). If another model answered, the response's `model` shows which one, and cost is computed with that model's prices. Turn this off with `llm.server_refusal_fallback: false`.

## Streaming and cancel
`LLMGateway.stream(..., on_text, cancelled, on_reset)`:
- Text arrives with personal identifiers already restored.
- If an attempt fails after text was shown and a retry starts over, `on_reset` is called first. The agent SSE stream sends this as a `reset` event, and clients discard the text of the current step.
- `cancelled()` is checked between chunks. When it becomes true, the HTTP stream to the provider is closed, which stops generation and billing, and a `CancelledError` carrying the partial text is raised.

## Budget
- `llm.monthly_budget_usd` (default 50; 0 = no limit) is checked before every call, against the spend since the first day of the month in the user's time zone.
- Over budget, the call fails with `402 budget_exceeded` and nothing is sent.

## Usage and cost records
- Every attempt (ok, error, refused, cancelled) is a row in `llm_usage`. A row holds:
  - model, requested model and fallback source
  - tokens: input, output, cache read, cache write
  - cost in USD
  - status, error kind and stop reason
  - latency and purpose (e.g. `agent:calendar`)
  - the run id
- **No prompt or reply text is stored.** Observability spans (`llm.call`) carry only sizes, counts, model, cost and outcome.
- `GET /v1/llm/usage?since=` sums calls, tokens and cost by model, by purpose and by status, and adds month-to-date spend.

## Personal data sent to the model (pseudonymization)
- With `llm.redact_pii_outbound: true` (the default), identifiers in the system prompt, user text and tool results are replaced before sending, with stable placeholders such as `[[EMAIL_1]]` or `[[PHONE_2]]`.
- What is detected:
  - email addresses
  - phone numbers (dates and times are excluded)
  - card numbers (Luhn-checked, so order numbers are left alone)
  - Indian PAN and Aadhaar numbers
  - IBANs
- The mapping exists only in memory, for one run.
- Real values are restored in the text shown to the user and in tool arguments, before the tool runs.
- Assistant turns are sent back with their placeholders unchanged.
- Secrets (API keys, tokens) are always removed one-way as `[[SECRET]]`, even when pseudonymization is off.
- Limitation: names, addresses and free-text health or financial details are **not** detected. M8 adds policy rules on top.

## Tests
Automated tests never reach a real model:
- `tests/conftest.py` makes building the real SDK client fail unless a test is marked `live`.
- Gateway and agent tests use `FakeProvider`, which plays back scripted replies, including thinking blocks with signatures, tool calls and errors.

`tests/agents/test_live.py` is an optional smoke test. It is skipped unless `LDA_LIVE_ANTHROPIC_API_KEY` is set, uses Haiku 5.5 and has a $1 budget.
