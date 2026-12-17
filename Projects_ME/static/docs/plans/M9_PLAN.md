# M9 plan: multi-agent coordination and workflow creator

**Risks**
- A router sends a request to the wrong assistant, with no recourse, or guesses when it should ask.
- Custom assistants, custom tools or MCP tools become a way around the M8 policy engine, the workspace boundary or the budget.
- A user-defined tool or MCP server reads secrets from the environment, or runs with more reach than intended.
- A workflow definition loops forever, recurses into itself, or triggers itself through its own side effects.
- A trigger fires twice (event redelivery, restart, poll overlap) and starts duplicate runs.
- A failed workflow leaves half-done changes, or claims to have undone something it cannot undo.
- An approval step blocks forever, or answering it twice runs a step twice.
- A workflow written from a natural-language description does something the user did not intend.

**Assumptions**
- One user. "Permissions" for a custom assistant means *narrowing* what the policy already allows: workspaces, a write ceiling and a budget. It never widens it.
- MCP integrations are local **stdio** servers listed explicitly in configuration. The MCP Python SDK is not installed, so a small JSON-RPC client speaks the published protocol (`initialize`, `tools/list`, `tools/call`). Remote (HTTP) MCP servers are not offered.
- "Restricted folder" for custom tools means:
  - each tool lives in its own folder under `<data_dir>/tools/` and runs there as a subprocess;
  - the subprocess gets a scrubbed environment, a timeout and an output cap;
  - it never receives API keys or the token.
- OS-level sandboxing (containers, seccomp) is out of scope for a desktop app. This is documented as a remaining risk.
- Built-in in-process actions (create a task, and so on) finish in milliseconds. Step timeouts are enforced where work can be interrupted: tool subprocesses, MCP calls, assistant steps, approvals and the whole run.

**Design** (decisions AD-73 onward)
- **Supervisor**: a LangGraph graph, run inline per request. Its patterns:
  - **router**: a learned-correction lookup first, then a structured model classification;
  - **parallel agents**: `Send` fan-out with a reducer;
  - **handoffs**: a `handoff` tool in every agent, followed by the supervisor up to a hop limit;
  - **subgraph**: a compiled worker subgraph;
  - **hierarchical teams**: the meeting, presentation and email graphs started as durable runs.

  Routing corrections are stored and reused, both as overrides for close matches and as examples in the routing prompt.
- **Custom assistants**: a versioned entity (`record_versions`). They are built into normal `AgentDef`s at run time, and the policy engine gets an *actor scope* (workspaces, write ceiling, budget) checked as a policy step.
- **Tool catalogue**: built-in tools, plus custom subprocess tools (pinned by hash and trusted explicitly), plus MCP tools. All of them are `ToolSpec`s, so the same validation, policy, approval and audit path applies.
- **Workflow language**: a pydantic-validated JSON/YAML definition.
  - Step types: `action`, `assistant`, `approval`, `if`, `foreach`, `repeat`, `set`, `workflow` (sub-workflow) and `fail`.
  - Each step can carry `when`, `retry`, `timeout`, `on_error` and `compensate`.
  - Expressions use a safe evaluator (whitelisted Python AST: no calls except a few pure helpers, no attribute access beyond data paths).
  - Definitions are versioned entities, and a run pins the version it started with.
- **Engine**: one LangGraph graph (`workflow`) that interprets the definition step by step.
  - A program-counter stack lives in the state, and LangGraph checkpoints after every step.
  - It runs through the existing `GraphRuntime`, so runs are durable and can be retried, cancelled, resumed and inspected.
  - Approval steps use `interrupt()` with per-step timeouts, escalation and rejection.
  - On failure, completed operations are compensated in reverse order. Each outcome is recorded as `compensated`, `compensation_failed` or `irreversible`.
- **Natural-language creation**: the model drafts a definition from a catalogue of actions. It is validated (with one repair round), shown with its steps and permissions, simulated with dry-run, and must be approved before its first real run. Every edit is a new version that needs approval again.
- **Triggers**:
  - time → M4 schedules;
  - task, calendar, application and workflow-completed events → an M3 event-hook subscriber;
  - file changes, a local inbox folder, calendar "starts soon" → a polling job with stored state.

  Each trigger firing has a dedup key, so redelivery never starts two runs. Chains are depth-limited, and a workflow ignores events caused by its own runs.

**Order of work**
1. Settings, models and migration 0008.
2. Expressions, definitions and the validator.
3. Actions with compensation.
4. The interpreter graph.
5. The workflow service: versions, approval, simulation and natural-language drafts.
6. Triggers.
7. Custom tools, the MCP client and the tool catalogue.
8. Custom assistants and actor scopes.
9. The supervisor.
10. API and CLI.
11. Tests, then live checks, then docs.
