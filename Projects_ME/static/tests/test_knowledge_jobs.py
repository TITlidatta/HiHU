from assistant.evaluation.retrieval_eval import evaluate
from assistant.jobs.worker import run_once


def make_docs(ws):
    (ws / "beacon").mkdir()
    (ws / "beacon" / "pilot.md").write_text("# Beacon pilot\n\nThe pilot budget is 40k for six stores.")
    (ws / "alpha.txt").write_text("Alpha cutover happens in April after the data migration.")
    (ws / "data.csv").write_text("sku,stores\nA1,6\nB2,4\n")
    (ws / "image.png").write_bytes(b"\x89PNG")
    (ws / ".hidden.md").write_text("secret budget")


def test_index_search_and_reindex(c, workspace):
    make_docs(workspace)
    assert c.indexer.index("main") == {"indexed": 3, "unchanged": 0, "skipped": 1, "removed": 0}
    hits = c.retriever.search("pilot budget")
    assert hits[0]["path"] == "beacon/pilot.md" and hits[0]["source"] == "S1"
    assert all("secret" not in h["text"] for h in c.retriever.search("budget"))

    assert c.indexer.index("main")["unchanged"] == 3
    (workspace / "alpha.txt").unlink()
    assert c.indexer.index("main")["removed"] == 1
    assert c.retriever.search("cutover") == []


def test_retrieval_eval(c, workspace):
    make_docs(workspace)
    c.indexer.index("main")
    result = evaluate(c.retriever, [{"query": "pilot budget", "expected": "pilot.md"},
                                    {"query": "unicorns", "expected": "nothing.md"}])
    assert result["hit_at_k"] == 0.5 and result["mrr"] == 0.5


def test_job_runs_and_finishes(c, workspace):
    make_docs(workspace)
    job = c.jobs.enqueue("knowledge.index", {"workspace": "main"})
    assert run_once(c) is True
    assert c.jobs.get(job["id"])["status"] == "done"
    assert run_once(c) is False  # queue empty


def test_failing_job_is_retried_then_failed(c):
    job = c.jobs.enqueue("knowledge.index", {"workspace": "missing"}, max_attempts=2)
    run_once(c)
    assert c.jobs.get(job["id"])["status"] == "queued"
    run_once(c)
    failed = c.jobs.get(job["id"])
    assert failed["status"] == "failed" and "not found" in failed["error"]
    assert c.jobs.retry(job["id"])["status"] == "queued"


def test_running_jobs_recover_after_crash(c):
    job = c.jobs.enqueue("briefing", {"day": "2026-03-04"})
    c.jobs.claim_next()  # worker "crashes" here
    assert c.jobs.recover() == 1
    assert c.jobs.get(job["id"])["status"] == "queued"
