"""The worker takes jobs from the queue and runs them, one at a time."""

import logging
import threading

from assistant.core.errors import AppError
from assistant.jobs.registry import HANDLERS

log = logging.getLogger(__name__)


def run_once(container) -> bool:
    """Run one job. Returns False when the queue is empty."""
    queue = container.jobs
    job = queue.claim_next()
    if job is None:
        return False
    handler = HANDLERS.get(job.kind)
    try:
        if handler is None:
            raise AppError(f"unknown job kind {job.kind!r}")
        queue.finish(job.id, handler(container, job.payload))
    except Exception as exc:
        log.warning("job %s (%s) failed: %s", job.id, job.kind, exc)
        message = exc.message if isinstance(exc, AppError) else f"{type(exc).__name__}: {exc}"
        queue.fail(job.id, message)
    return True


def run_forever(container, stop: threading.Event, poll_seconds: float = 1.0) -> None:
    container.jobs.recover()
    while not stop.is_set():
        if not run_once(container):
            stop.wait(poll_seconds)
