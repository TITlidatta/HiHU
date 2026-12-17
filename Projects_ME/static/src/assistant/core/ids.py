import uuid


def new_id(prefix: str = "") -> str:
    """Short unique id, e.g. new_id("task") -> "task_3f2a9c1b8d7e"."""
    return f"{prefix}_{uuid.uuid4().hex[:12]}" if prefix else uuid.uuid4().hex[:12]
