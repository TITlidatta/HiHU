# M8 plan: safety, control and trust

**Risks**
- Content written by someone else (a vendor note, an email, a web clip) steers an assistant into acting.
- An assistant or workflow takes an action that the user did not approve, or that the user's rules forbid.
- A preview or approval shows something different from what will run.
- History is edited without trace.
- PII reaches the model provider or the logs.
- Deleted data survives in backups, indexes, checkpoints, logs or exports.
- Unusual spend or access goes unnoticed.

**Assumptions**
- One user, one token. Policy rules are the user's own file, not roles.
- Pattern-based injection detection is enough when combined with approvals and the absence of any sending capability. A model-based classifier is not needed yet.
- Person names can be detected only when the assistant knows them (configuration, profile, memory).
- The audit anchors file in the data directory, plus anchors in exports, is an acceptable level of tamper evidence for a personal app.

**Decisions** (AD-65 to AD-72 in ASSUMPTIONS_AND_DECISIONS.md)

**Order of work**
1. Settings, models and migration 0007.
2. The policy engine, the security monitor, the PII vault and the audit anchors, wired into the container.
3. Agent integration, then graph integration.
4. Previews.
5. Data export and erasure.
6. API and CLI.
7. Tests.
8. Migration and live checks.
9. Docs.
