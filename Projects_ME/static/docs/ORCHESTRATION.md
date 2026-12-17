# One entry point, custom assistants, custom tools and MCP

## The supervisor: `POST /v1/ask`

Send any request. The supervisor decides which assistant or assistants handle it.

```json
POST /v1/ask {"message": "what's on tomorrow, and add 'buy milk'"}
→ {"run_id": "gr_…", "status": "answered", "reply": "**Calendar**\n…\n\n**Tasks**\n…",
   "route": {"method": "model", "confidence": 0.92, "choices": [{"assistant": "calendar", …}, {"assistant": "task", …}]},
   "results": [{"assistant": "calendar", "reply": "…", "conversation_id": "…", "approvals": []}, …]}
```

`status` is one of:
- `answered`;
- `needs_clarification`: the reply is a question for you;
- `no_fit`: the reply says that no assistant can do this, and lists what they can do.

**How it routes**, in order:
1. A forced choice (`"assistants": ["task"]`) or an explicit `@task …` at the start of the message.
2. **Learned corrections.** If you told it earlier that a similar request belongs elsewhere (`POST /v1/routing/corrections {text, assistants, wrong}`), and the new request is similar enough (`routing.correction_similarity`, word overlap), it routes that way without asking the model.
3. Otherwise, one structured model call. It sees every assistant's description (including your custom assistants) and your recent corrections. It picks one assistant, several (only for independent parts), a clarifying question, or "nothing fits". Below `routing.min_confidence` it asks instead of guessing.

**LangGraph patterns used** (graph `supervisor`, persisted and checkpointed like every graph run):

| Pattern | Where |
|---|---|
| Router | the `route` node: `Command(goto=…)` |
| Parallel agents | one `Send("worker", …)` per chosen assistant; `results` merged with an add reducer, reply kept in routing order |
| Subgraph | `worker` runs a compiled `team` subgraph for its assistant |
| Handoffs (network-style, bounded) | inside `team`: an agent's `transfer_to_assistant` tool makes the subgraph continue with another assistant, up to `routing.max_handoffs` |
| Hierarchical team | the meeting, presentation and email assistants are their own durable graphs; the worker starts the run and returns its id. They run in the background with their own approvals. If their input is missing, the supervisor asks for it |

No extra agents were invented. The supervisor is not an assistant itself: it never acts. Every assistant it calls is an ordinary agent run, with the same policy engine, approvals, PII vault and audit as `POST /v1/assistants/{name}/chat`.

## Custom assistants: `/v1/custom-assistants`

```json
{"name": "planner", "title": "Week planner", "description": "Plans my week (used for routing)",
 "instructions": "You help me plan…", "model": null,
 "tools": ["list_tasks", "create_task", "plugin_word_count", "mcp_fake_lookup"],
 "workspaces": ["work"], "write_access": "propose", "max_steps": 8, "monthly_budget_usd": 2.0}
```

- They are **versioned** (`GET …/versions`); updates need `If-Match`.
- They can be used everywhere: chat (`/v1/assistants/planner/chat`), the supervisor, and workflow `assistant` steps.
- Reserved names (built-in assistants, `supervisor`, `workflow`, `meeting`…) are refused. Tools must exist, and custom tools must be trusted.
- **Limits are enforced by the M8 policy engine** as an actor scope. A scope can only narrow what your rules allow, never widen it:

  | Limit | Effect |
  |---|---|
  | `workspaces` | outside them: the generic "not found or not permitted"; document search is narrowed to them |
  | `write_access: none` | every write is denied |
  | `write_access: propose` | every write becomes an approval (even in `apply` mode) |
  | `write_access: auto` | the normal defaults and your rules apply |
  | `monthly_budget_usd` | its own model spend this month (by `llm_usage.assistant`); refused when it is used up |
  | `max_steps` | tool-loop steps per request (never above `llm.agent_max_steps`) |

## Custom tools (plugins)

A custom tool is a folder under `<data_dir>/plugins/<name>/` with a `tool.yaml`:

```yaml
name: word_count                    # must match the folder name
description: Count words in a text
command: ["python", "main.py"]      # argv, no shell; "python" = the assistant's own Python
input_schema:                       # JSON Schema object; unknown fields are rejected
  type: object
  properties: {text: {type: string}}
  required: [text]
risk: none                          # none | low | high (default high)
timeout_seconds: 10
```

- **Running.** The arguments arrive as JSON on stdin, and the result goes to stdout (JSON or text). The process starts in the tool's own folder with a minimal environment: no API key, no local token, no `LDA_*`. It runs with a timeout (`tools.timeout_seconds`) and an output cap (`tools.max_output_bytes`).
- **Trust.** A tool is not offered to anyone until you trust it: `POST /v1/tools/plugin_word_count/trust {digest}` or `lda tools trust plugin_word_count`.
  - Trust is pinned to the SHA-256 of every file in the folder.
  - Any change disables the tool until you trust it again, and the hash is checked again before every run.
  - Passing the `digest` you reviewed makes trust fail if the folder changed in the meantime.
- **Use.**
  - As an assistant tool: `plugin_<name>`, listed in a custom assistant's `tools`.
  - As a workflow action: `tool.<name>`.

  Every call goes through the policy engine (action `tool.<name>`, marked external, so it is always audited), validation, approvals (by risk) and injection screening.

## Local MCP servers

Configure them explicitly; nothing is discovered:

```yaml
tools:
  mcp_servers:
    - name: notes
      command: ["node", "C:/tools/notes-mcp/index.js"]   # argv, no shell
      env: {NOTES_DIR: "C:/Users/me/notes"}               # never the assistant's own secrets (refused)
      tools: null                                         # or an allow-list of tool names
      risk: high                                          # default risk of every tool
      read_only_tools: [search_notes]                     # these are risk none
      timeout_seconds: 30
```

- **Transport and protocol.** The client speaks MCP over stdio (newline-delimited JSON-RPC 2.0): `initialize`, `tools/list` with pagination, `tools/call`, and answers to `ping`.
- **Refused requests.** Server-to-client requests such as sampling, elicitation and roots are refused, so an MCP server cannot make the assistant call a model or read files.
- **Tools as specs.** Tools become `mcp_<server>_<tool>` for assistants and `mcp.<server>.<tool>` for workflows, under the same policy, approval, audit and screening as everything else. Every call is audited (marked external).
- **Inspection.** `GET /v1/mcp/servers` shows status and tools, and `POST /v1/mcp/servers/{name}/refresh` restarts a server.
- **Lifecycle.** Servers start on first use and stop when the assistant shuts down.
- **Not offered.** Remote (HTTP) MCP servers are not offered, and the MCP Python SDK is not used (see AD-80).
