# M7 plan: LangGraph assistants, durable runs and long-term memory

**Risks**
- A workflow is re-run after a crash or a double click and creates tasks twice.
- An approval step is bypassed, or a second "approve" repeats a side effect.
- The email assistant ends up sending, or appearing to send, mail.
- A transcript or thread tells the assistant what to do.
- One failing model call loses all the work of a long run.
- Graph state (transcripts, drafts) is kept forever, or leaks into logs or tracing.
- Memory silently overwrites a fact with a contradictory one.
- A generated deck contains script, external loads, or numbers nobody can source.

**Assumptions**
- LangGraph 1.x with `langgraph-checkpoint-sqlite` gives everything needed: checkpoints, interrupts, `Send`, `Command`, `RetryPolicy`, history. Nothing is re-implemented.
- The checkpointer shares `assistant.db`, and its tables are created by an app migration.
- Owner and deadline rules are English-centric (the seed transcripts are English, with some Hinglish).
- Images come only from an explicitly configured local command. No image API ships.

**Decisions** (AD-56 to AD-64 in ASSUMPTIONS_AND_DECISIONS.md)

**Order of work**:
1. Settings and models, then migration 0006 (with the checkpoint DDL).
2. The runtime (jobs, streaming, settle, resume, replay, branch, sweep, purge).
3. The memory service and the memory subgraph.
4. The meeting graph, then the email graph, then the presentation graph.
5. Container, API and CLI.
6. Tests with a scripted model.
7. Live server checks, then docs.
