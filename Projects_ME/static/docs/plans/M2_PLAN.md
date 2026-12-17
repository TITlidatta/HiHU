# M2 plan: Data layer

**Risks**
- Power loss mid-write corrupts the DB or leaves half a change (Marcus's battery).
- An upgrade changes the schema and old data does not open ("two releases later").
- Two writers (background job + interactive request) silently overwrite each other.
- Deleting a project removes more (or less) than the user expects.
- History grows forever; a year-old scrap is never cleaned up.
- FTS index drifts from the base tables.

**Assumptions**
- Single process owns the DB; other processes (CLI) may read/write briefly. SQLite WAL handles that.
- Personal-scale data (10^5 records), so simple queries + indexes suffice.

**Unknowns in the brief (decisions)**
- Merge strategy: field-level + line-based three-way for text, otherwise explicit conflict (AD-15).
- Delete semantics: soft delete + recycle-bin window + purge (AD-16).
- Downgrades: every migration has a downgrade; data-destroying downgrades are additionally protected by the automatic pre-migration backup.

**Done when**
- Migrations go up/down/up on a temp DB; startup upgrade takes a backup first.
- History/restore works (restoring creates a new version, never rewrites history).
- Stale writes: different fields merge, same field conflicts with nothing written, concurrent threads never lose an update.
- FTS: accents folded, non-Latin text found, hostile query syntax harmless, deleted items hidden.
- Cascade rules match docs/DATA_MODEL.md (tested).
- Retention purges old deleted items, caps versions, audit chain verifies and detects tampering.
