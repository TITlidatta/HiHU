"""File rules: list, read, write and delete inside workspaces only."""

import shutil

from assistant.core.errors import NotFound
from assistant.safety.audit import Audit
from assistant.security.workspace import resolve

MAX_READ_BYTES = 2_000_000


class FileService:
    def __init__(self, workspaces: dict[str, str], audit: Audit):
        self.workspaces = workspaces
        self.audit = audit

    def list_workspaces(self) -> list[str]:
        return list(self.workspaces)

    def all(self, ws: str, path: str = "") -> list[dict]:
        folder = resolve(self.workspaces, ws, path)
        if not folder.is_dir():
            raise NotFound("folder not found")
        return [{"name": p.name, "is_dir": p.is_dir(), "size": p.stat().st_size}
                for p in sorted(folder.iterdir()) if not p.name.startswith(".")]

    def read(self, ws: str, path: str) -> str:
        file = resolve(self.workspaces, ws, path)
        if not file.is_file():
            raise NotFound("file not found")
        return file.read_bytes()[:MAX_READ_BYTES].decode("utf-8", errors="replace")

    def write(self, ws: str, path: str, content: str, actor: str = "user") -> dict:
        file = resolve(self.workspaces, ws, path)
        file.parent.mkdir(parents=True, exist_ok=True)
        tmp = file.with_suffix(file.suffix + ".tmp")
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(file)  # atomic: readers never see half a file
        self.audit.record(actor, "file.write", f"{ws}:{path}")
        return {"path": path, "size": file.stat().st_size}

    def delete(self, ws: str, path: str, actor: str = "user") -> None:
        """Move to <workspace>/.trash instead of deleting for real."""
        file = resolve(self.workspaces, ws, path)
        if not file.exists():
            raise NotFound("file not found")
        trash = resolve(self.workspaces, ws, ".trash")
        trash.mkdir(exist_ok=True)
        shutil.move(str(file), str(trash / file.name))
        self.audit.record(actor, "file.delete", f"{ws}:{path}")

    def search(self, ws: str, q: str, limit: int = 50) -> list[str]:
        root = resolve(self.workspaces, ws)
        return [p.relative_to(root).as_posix() for p in root.rglob("*") if q.lower() in p.name.lower()][:limit]
