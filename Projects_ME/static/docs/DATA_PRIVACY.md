# Data privacy

## What stays on the machine
Everything: the database, backups, logs, observability, crash reports, exports, artifacts, the PII vault and the audit anchors. There is no telemetry, no cloud database and no sync.

## What leaves the machine
Only **model calls to Anthropic**, through one gateway, with the user's own key. Before a request is sent:
- **Secrets** (API keys, tokens, passwords, private keys) become `[[SECRET]]`.
- **PII** becomes placeholders such as `[[EMAIL_1]]` and `[[PERSON_2]]`:
  - emails, phones, cards (Luhn-checked), IBAN, PAN, Aadhaar, IFSC, bank accounts and addresses;
  - **person names** the assistant knows: `safety.pii_names`, the profile name, and people in memory.
- The same value always gets the same placeholder **within a conversation**. The mapping is stored locally in `pii_vault` and restored in replies, tool arguments and stored messages, so the model sees `[[PERSON_1]]` on every turn.
  - Earlier turns from history are pseudonymised too (fixed in M8).
- Content above `knowledge.max_context_sensitivity` (default `confidential`) is never put in a model request.
- Image generation runs only through an explicitly configured **local** command.

Logs and observability never hold message, document or transcript text. They record ids, counts, field names and outcomes. The audit trail records ids, decisions and reasons, never content.

## Your rights
| Right | How | Notes |
|---|---|---|
| See everything | `POST /v1/data/export` (job) or `lda data export` | A zip with every table as JSON Lines, the profile, `config.yaml`, artifacts, the audit anchors and a manifest (SHA-256 per file, audit head). `.env` and keys are **never** exported. Binary columns (vectors, checkpoint blobs) are derived and listed as skipped |
| Delete one thing for good | `POST /v1/data/erase` (dry run by default) or `lda data erase <type> <id>` | See below |
| Delete everything | `lda data erase-all --yes` (server stopped) | Keeps `config.yaml` and `.env` unless `--no-keep-config`. Workspace folders are never touched |
| Know why the assistant believes something | `GET /v1/memories/{id}/why` | Every fact has sources |
| Correct or forget a memory | Memory API | Deletion is a normal (recoverable) delete. Use erase for permanent removal |

## Verified erasure
Types: task (with sub-tasks), note, event, project, conversation, memory, meeting (optionally with its tasks), graph_run, email_draft, artifact, document (optionally the file).

1. **Plan.** The item, its dependants and its derived copies:
   - edit history (`record_versions`);
   - full-text indexes;
   - vectors (`doc_chunks`);
   - graph checkpoints and writes;
   - memories learned *only* from it, and their sources;
   - the conversation's PII vault;
   - cached copies: idempotency responses, outbox and feed payloads, job payloads and results, approvals, observability index rows;
   - derived drafts and artifacts.
2. **Erase in the live database** in one transaction with `PRAGMA secure_delete=ON` (freed pages are zeroed), then FTS `optimize`, and a WAL checkpoint (TRUNCATE).
3. **Erase everywhere else.**
   - Every backup in `backups/` gets the same statements, then `VACUUM`.
   - Log, observability and crash-report lines that mention it are removed.
   - Exports and generated artifacts that contain it are deleted.
4. **Verify.** Search every table and column of the live database and of each backup, plus FTS (by phrase), for:
   - the item's ids;
   - its text fingerprints (the first 120 characters of each text field, normalised).

   Also search the raw database and WAL bytes for the text, and every log, observability, crash, export (inside the zips) and artifact file. If only raw residue remains, run `VACUUM` and verify again.
5. **Receipt.** `erasure_receipts` keeps counts, where it searched, and the SHA-256 of each fingerprint (never the values). The audit trail records `data.erased` with ids only. The audit anchor is updated.

**Consistency with audit and retention.**
- The audit trail holds ids, never content, so it is kept and still verifies after an erasure. The item's ids may therefore remain in `audit_log` and in the receipt, by design. Verification checks the ids everywhere else.
- Erasure bypasses the recycle bin.
- If the same text exists in **another** record (the user wrote it twice), it is reported under `other_records_with_same_text`, not deleted.

**Limits.**
- Copies outside the data directory (file-system snapshots, cloud sync of the folder, OS swap) are beyond the app.
- A **document** is removed from the index, but the file stays in the workspace unless `delete_file` is set. Otherwise the next scan indexes it again.
- Text fingerprints need at least 12 characters, so very short values (a 4-letter title) are checked by id only.

## Retention
Kept until the retention settings say otherwise (`retention.*`, `graphs.retention_days`, `memory.extracted_retention_days`). Daily maintenance:
- purges expired data and orphaned PII vault entries;
- purges security counters older than 30 days;
- runs the alert checks;
- anchors the audit head.
