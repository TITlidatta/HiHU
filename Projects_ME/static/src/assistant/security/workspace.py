"""Workspace boundary: a file path must stay inside its workspace folder."""

from pathlib import Path

from assistant.core.errors import Forbidden, NotFound


def resolve(workspaces: dict[str, str], ws: str, rel_path: str = "") -> Path:
    """Return the real path, or refuse if it escapes the workspace (../, links, absolute paths)."""
    if ws not in workspaces:
        raise NotFound(f"workspace {ws!r} not found")
    root = Path(workspaces[ws]).resolve()
    target = (root / rel_path).resolve()
    if target != root and root not in target.parents:
        raise Forbidden("path is outside the workspace")
    return target
