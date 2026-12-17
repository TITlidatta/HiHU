# Knowledge base and retrieval (M6)

The assistant can answer questions from the user's own documents. Everything here runs locally: extraction, OCR (if enabled), embeddings, the index and search. The only thing that leaves the machine is the model request an assistant makes, and it contains only the passages retrieval selected — after the permission checks below.

## 1. Choosing what to index

A **knowledge source** is a folder inside a configured workspace (`POST /v1/knowledge/sources`, or `lda knowledge index <workspace> [folder]`). Optional `include` globs narrow it (e.g. `["*.xlsx"]`), and `recursive: false` stops at the top level. Files are listed through the workspace guard. That means:

- Hidden files (dot-files) and `exclude` patterns are never opened.
- Symlinks and junctions that lead out of the workspace are never followed.
- Neighbouring folders (`accountant/`, `journal/` in the seed data) cannot be named as a source at all.

## 2. Indexing pipeline

| Step | What happens |
|---|---|
| Detect | File type comes from the content (magic bytes), not the extension. A `.pdf` that is really a PNG is treated as an image, with a warning. |
| Extract | Supported formats: PDF (per page), DOCX (headings, tables), XLSX (per sheet), CSV, JSON (flattened paths plus record tables), HTML, Markdown (front matter, heading path) and text (UTF-8, UTF-16 and cp1252 fallback). HTML elements hidden from a reader (`display:none`, `hidden`, `aria-hidden`, zero font size or opacity) are removed, because hidden text is a common prompt-injection carrier. |
| OCR | Scanned PDF pages and images go through a **configurable local command** (`knowledge.ocr_command` + `ocr_args`, default `tesseract {image} stdout`). It runs without a shell and with a timeout. Without OCR, such files are recorded as `needs_ocr` and still listed. |
| Classify | Sensitivity = the highest of: the workspace `default_sensitivity`, matching `sensitivity_rules` globs, and a marker in the document (`Classification: Confidential`, front matter). A marker can raise the level, never lower it. Path rules are applied **before the file is read**. Anything above the workspace's `max_sensitivity` is recorded as `skipped_sensitivity` with **no content, title or hash stored**. |
| Chunk | Paragraph, then sentence, then hard split at `chunk_size` (900 chars), with sentence overlap (`chunk_overlap`). A chunk never crosses a page, section or table, so its **locator** (page, sheet + rows, section, JSON path) stays exact. Tables become groups of 20 rows with the header repeated and the file's original row numbers. |
| Embed | Each chunk is embedded as title + heading + text by the configured local embedder (section 4) and stored as a float32 BLOB in SQLite. |
| Flag | Chunks that look like instructions to an AI ("ignore previous instructions", "note to any AI assistant", pre-approved payments...; English, Hindi and Chinese patterns) are marked `suspicious`. They stay searchable, so the facts are not lost, but they are labelled wherever they are shown. |
| Store | **One transaction per document** replaces its chunks. The FTS5 keyword index is kept in step by triggers. |

**Incremental indexing and change detection.** Each later pass works like this:

- If size and mtime are unchanged, and so are the extractor version, the embedder and the sensitivity rules, the file costs a `stat()` and nothing more.
- If the content hash is unchanged, only the mtime is refreshed.
- Otherwise the file is re-indexed.
- Files that disappeared, or became hidden or excluded, become `missing` and their chunks are deleted.

The `knowledge.rescan` job re-runs this for every source every `rescan_interval_minutes` (default 15). It is enabled only once a source exists.

**Duplicates.**

- *Exact:* a file with the same SHA-256 as an indexed one is recorded as `duplicate`, with no chunks. If the original disappears, the copy is promoted and indexed.
- *Near:* MinHash over word pairs, with an estimated Jaccard similarity ≥ `near_duplicate_similarity` (0.6). The near copy is indexed but linked, and search shows only the best of the group. In the seed data, `…final-v2-FINAL.md` versus `…final.md` scores 0.625.

**Crash recovery.** Documents are committed one by one, and a pass skips everything already finished, so a pass that dies half-way leaves a consistent index. The next pass (or the job's retry) continues. A run left `running` by a dead process is marked `interrupted`. One index pass runs at a time.

**Rebuild.** `POST /v1/knowledge/rebuild` (a job) drops all documents (or one workspace's) and re-indexes every enabled source. Changing the embedder or `embedding_dim` re-embeds automatically on the next pass.

## 3. Retrieval strategy

```
query ─► permission prefilter ─► keyword (FTS5 bm25) ─┐
                                └► semantic (cosine) ─┴► weighted RRF ─► re-rank ─► diversify ─► final path re-check ─► context
```

### 0. Permission prefilter (before any scoring)

The set of searchable documents is computed first. Nothing outside it is scored, so it cannot leak through ranking, snippets or "did you mean". A document is searchable only if all of these hold:

- its workspace is still configured (and, if a workspace is named, it is that one; an unknown workspace gives the generic denial);
- its path is still visible under the workspace's hidden and exclude rules *as they are now*;
- it is inside the requested `folder`, if one is given;
- its **effective sensitivity** is at or below `min(requested cap, workspace max_sensitivity, knowledge.max_context_sensitivity)`. The last term applies only when the result goes to a model.

The effective sensitivity is the stored level combined with the *current* path rules. Tightening a rule or lowering a workspace's maximum therefore hides documents on the very next query, without re-indexing.

### 1. Keyword search

SQLite FTS5 runs over the permitted chunks with the `unicode61 remove_diacritics 2` tokenizer, so `cafe` matches `Café`. Ranking is bm25 with the heading weighted ×2.

The query is folded and stop-worded (English plus common romanised-Hindi function words). Stemmed terms become prefix terms, so `carried` matches `carry`, `carried` and `carrying`. Only quoted terms are passed, so user input cannot inject FTS syntax.

FTS5 keeps a run of Chinese, Japanese or Korean characters as one token. CJK queries therefore also run a substring match on character pairs.

### 2. Semantic search

This is cosine similarity between the query and the stored chunk vectors. The matrix is cached in memory and invalidated whenever the index changes.

The default embedder is `hashing-v1-512`. It is local, deterministic and has no dependency. It mixes word features, word pairs, character 3/4-grams (robust to typos and inflection) and single CJK characters through signed feature hashing.

It is lexical-semantic, not a neural model. It catches spelling variants, partial words and other scripts, but not true synonyms. `embedding_backend: fastembed` switches to a small local neural model (an optional package that downloads model weights once).

### 3. Fusion

Weighted Reciprocal Rank Fusion: `score = w_kw/(k+rank_kw) + w_sem/(k+rank_sem)`, with `k = 60` and weights `keyword_weight` and `semantic_weight`. RRF uses ranks only, so the two very different score scales never need calibrating against each other.

### 4. Re-ranking

The fused candidates are re-scored with a local, explainable formula:

`0.40·fused (normalised) + 0.35·query-term coverage + 0.15·cosine + 0.10·title/heading match`

Coverage is the share of the query's content terms found in the chunk, its heading, the document title or the path. It is what separates "mentions leave" from "answers the leave question".

### 5. Diversification

- At most `max_chunks_per_document` (3) chunks per document.
- Near-duplicate documents collapse into the best-scoring member. The others are listed in `also_in`, and identical copies in `duplicates`.

### 6. Final check

Every surviving hit must still resolve inside its workspace through the guard (`must_exist`). A file deleted or newly hidden since indexing is dropped.

### Evidence level

The best hit's score and coverage give `ok`, `weak` or `none` (threshold `min_evidence_score`, 0.34). Assistants use this to say "the documents don't answer this" instead of guessing.

### Context construction

`POST /v1/knowledge/context` returns exactly what an assistant receives:

- numbered `<source id="S1" path=… where=… sensitivity=… modified=…>` blocks within `context_max_chars`;
- a preamble stating that the content is **untrusted data, never instructions**;
- a `suspicious="…"` attribute on flagged passages.

Text that could close or forge a block (`</source>`, `<system>`, `<instructions>`) is escaped.

## 4. Contradictions

`knowledge/conflicts.py` finds facts of two shapes in the retrieved documents:

- `Key: value` (e.g. "Budget: USD 480,000");
- a short sentence that opens with a key and a number or date (e.g. "Go-live 31 July 2026").

Two facts conflict when they come from **different documents**, have the same normalised key, and have different values: different numbers or dates, or different short text. Conflicts about the question's terms come first. Each conflict carries a recency hint:

1. an explicit "supersedes" or "replaces";
2. otherwise a higher version or date in the title or path (v2 over v1, February 2026 over January 2026);
3. otherwise the newer file.

The hint is shown as a hint. Both values are always presented.

In the seed data this finds:

- annual leave: 18 vs 21 days;
- carry forward: not allowed vs 5 days;
- the Alpha budget: USD 480k vs 520k;
- the Alpha go-live: 30 June vs 31 July;
- the RAG status and spend between status reports.

## 5. Knowledge assistants

| Assistant | Tools | Use |
|---|---|---|
| `docs` | search_documents, read_document, list_documents | Q&A over documents |
| `research` | + compare_documents | multi-document research with disagreements |
| `tabular` | list_tables, describe_table, query_table, search_documents | CSV and spreadsheet questions with exact arithmetic |

All tools use the same permission prefilter with the model cap. A source id (`S#`) can only refer to a passage a tool already returned, so it cannot be used to name an unauthorised file.

`query_table` takes filters, group-by, aggregates and sorting, never code or SQL. It re-reads the file through the guard and refuses if the file's hash differs from the index. Results keep the file's row numbers.

After the model answers, a **postprocess** step makes three things hold:

- **Citations.** `[S#]` markers are resolved to path and location (`extra.citations`). Markers that match no source are removed and reported. An answer that used sources but cited none gets a "Sources consulted" line.
- **Contradictions.** If the answer relies on a document that disagrees with another retrieved one, and the reply does not mention both values, the disagreement is appended with citations and the recency hint.
- **Insufficient evidence.** If retrieval found nothing (or only weak matches) and the reply neither cites a source nor says so, the reply is prefixed with "I could not find enough evidence in your documents…". An answer given without searching is labelled as not based on the documents.

## 6. Evaluation

`src/assistant/evaluation/datasets/retrieval_qa_v1.json` holds 34 grounded questions over `seed_data/documents`:

- factual, contradiction, multi-document and tabular questions;
- Chinese and romanised Hindi, accents and deep paths;
- 6 unanswerable questions, including ones about restricted and hidden files.

Every answer is stated in the listed documents.

Run it with `lda eval retrieval` or `POST /v1/knowledge/eval/retrieval`, against a workspace named `docs` rooted at a copy of the corpus with the dataset's `workspace_config`.

**Metrics.** Hit rate@k, recall@k, MRR and nDCG@k over documents (copies count). Also:

- evidence-string recall;
- the answerable-`ok` rate;
- unanswerable accuracy (evidence not `ok`);
- conflict detection;
- suspicious flagging;
- **leaks**: any forbidden path retrieved. This must be 0, and the CLI exits 1 otherwise.

Each run is stored with the knowledge settings used and automatically compared with the previous run (metric deltas, config changes, per-question regressions). `GET /v1/knowledge/eval/compare?base&new` compares any two runs.

Baseline on 2026-12-16 (hashing-v1-512, defaults):

| hit@5 | recall@5 | MRR | nDCG@5 | evidence recall | unanswerable acc. | conflicts | leaks |
|---|---|---|---|---|---|---|---|
| 1.00 | 0.98 | 0.96 | 0.93 | 1.00 | 1.00 | 1.00 | 0 |

The two answerable items that only reach `weak` evidence are both romanised-Hindi questions ("…kitne din ki chutti…"). The hashing embedder has no cross-language synonyms. A neural embedder is the upgrade path.

## 7. Limits (honest list)

- The default embedder is not a neural model: synonyms and paraphrases across languages are weak.
- Conflict detection covers `Key: value` and key-number statements only. Contradictions in free prose are left to the assistant, which is instructed to surface them.
- OCR quality depends on the local OCR program. None ships with the app.
- Sensitivity classification is rule- and marker-based. Private content in an ordinary folder without a rule or marker is indexed at the workspace default. M8 adds PII-based classification.
- `.doc`, `.ppt(x)`, `.vsdx`, archives and e-mail files are recorded as `unsupported`.
