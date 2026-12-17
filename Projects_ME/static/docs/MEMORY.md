# Long-term memory (M7)

Code: `src/assistant/memory/profile.py` (`MemoryService`) and `src/assistant/graphs/memory_graph.py` (the extraction subgraph used by the meeting and email graphs).

Memories are facts about the user's world, stored as subject / predicate / object, each with a confidence and a source. They live in SQLite (`memories`, `memory_sources`), so they survive restarts, backups and restores.

## How memories are written

| Path | Source | Behaviour |
|---|---|---|
| `remember()` | You, explicitly (API or chat) | Confidence 1.0. A new explicit value for the same subject+predicate **supersedes** the old one (the old one is kept as `superseded`) |
| `observe()` | Extracted by a graph (meeting, email) | Must reach `memory.min_confidence` (0.6). The excerpt must appear **verbatim** in the source, otherwise the fact is dropped |

Extraction is done by the memory subgraph (`extract_facts → store_facts`). It never fails the parent run: errors are recorded in the report. The source text is treated as untrusted data.

## Duplicates, conflicts, staleness

- **Same fact again.** Merged into one memory with a combined confidence `1 − (1−a)(1−b)`, and one more `memory_sources` row.
- **Different value for a single-valued predicate.** Both memories are marked `conflicted`, each listing the other in `conflict_with`. **Nothing is silently resolved.** You resolve with `POST /v1/memories/{id}/resolve`. Predicates in `memory.multi_valued_predicates` (e.g. `works on`, `knows`, `member of`) do not conflict.
- **Stale.** Not confirmed for `memory.stale_after_days` (180). Flagged in `GET /v1/memories/{id}` and listed by `GET /v1/memories/stale`. Stale memories are not deleted automatically.
- **Expiry.** Facts with a `valid_until` in the past become `expired`. If `memory.extracted_retention_days` > 0, extracted (never explicit) memories older than that are erased. Both happen in the maintenance job.

## Provenance: "why do you think that?"

`GET /v1/memories/{id}/why` returns every source:
- its kind (explicit, meeting, email);
- its reference (run id, meeting id);
- a short excerpt;
- when it was seen;
- the confidence it contributed.

## Corrections and deletion

| Action | Endpoint |
|---|---|
| Correct a value (version history kept; source `user_correction`; memories it conflicted with are superseded) | `PATCH /v1/memories/{id}` with `If-Match` |
| Merge two memories | `POST /v1/memories/{id}/merge` |
| Resolve a conflict (keep one) | `POST /v1/memories/{id}/resolve` |
| Forget (soft) / erase (hard, sources too) | `DELETE /v1/memories/{id}` / `?erase=true` |
| Relationship view for an entity | `GET /v1/memories/graph?entity=Arjun` |

## Use in prompts

`for_prompt()` gives assistants active and conflicted memories, with conflicts labelled as such, so a model is never told one side of a conflict as fact.
