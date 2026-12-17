# M6 plan: knowledge base and RAG

**Risks**
- A document outside the permitted boundary (a neighbouring folder, a hidden file, a restricted file) ends up in search results or in a model prompt.
- Private content gets copied into the index even though it is too sensitive to use.
- Text inside a document (a hidden HTML paragraph, a vendor note) tells the assistant to act.
- An answer sounds confident but is not supported by the documents, or cites a source that does not exist.
- Two documents disagree and the assistant silently picks one.
- Re-indexing a large folder is slow, or a crash half-way corrupts the index.
- Retrieval quality drifts as settings change, and nobody notices.
- Tests depend on downloads (embedding models, OCR) or the network.

**Assumptions**
- SQLite stays the only store: FTS5 for keywords, vectors as BLOBs, with numpy for similarity. At personal-folder scale (tens of thousands of chunks) a brute-force cosine is fast enough.
- No model download is acceptable by default, so the default embedder is a local hashing embedder. A neural local embedder (fastembed) is optional.
- OCR is an external local program chosen by the user. None is bundled.
- Sensitivity comes from workspace rules and in-document markers (PII-based classification arrives in M8).

**Decisions** (AD-46 to AD-55)
- Permission prefilter before scoring; effective sensitivity re-derived from current rules at query time.
- Skipped-for-sensitivity documents keep no content, title or hash.
- Hybrid FTS5 + cosine with weighted RRF and an explainable local re-rank.
- MinHash near-duplicate detection; exact duplicates by hash.
- One transaction per document; incremental passes by size/mtime/hash.
- Hidden HTML removed; injection-like chunks flagged, not dropped.
- Citations, conflicts and insufficient-evidence enforced after the model answers.
- Table queries are declarative and re-check the file hash.
- Rule-based contradiction detection with recency hints.
- A stored, versioned evaluation with automatic comparison.

**Order of work**: extraction → chunking/embeddings → indexer → retrieval → conflicts → agents + tables → container/jobs/API/CLI → evaluation dataset and runner → tests → migration check → live server check → docs.
