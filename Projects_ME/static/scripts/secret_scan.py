"""Scan the files that would be committed for secrets. Exit code 1 if any are found.

Files: what git would commit (tracked + untracked-but-not-ignored), or every file
outside ignored folders when git is not available. Values are never printed in
full: findings show the file, line, rule and a masked preview.

Rules: Anthropic keys, other common API-key formats, private keys, and - in
``.env.example`` - any non-placeholder value for a secret setting. The fake keys
used by the tests (marked FAKE / fake) are allowed.

Usage:  python scripts/secret_scan.py [--root PATH]
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

RULES = [
    ("anthropic-key", re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}")),
    ("openai-key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9]{32,}")),
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("private-key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
]
SECRET_SETTINGS = re.compile(r"^\s*(ANTHROPIC_API_KEY|LDA_API_TOKEN|OPENAI_API_KEY)\s*=(.*)$", re.M)
PLACEHOLDER = re.compile(r"^(|<.*>|your[-_ ].*|change[-_]?me|xxx+|\.\.\.|sk-ant-\.\.\.)$", re.I)
ALLOW = re.compile(r"fake|FAKE|example-only|AAAAAAAAAAAAAAAAAAAA")
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".mypy_cache", ".ruff_cache", ".pytest_cache",
             "dist", "build"}
TEXT_SUFFIXES = {".py", ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".env", ".example",
                 ".sh", ".ps1", ".html", ".csv", ".eml", ".ics", ".lock", ""}


def candidate_files(root: Path) -> list[Path]:
    try:
        out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=root,
                             capture_output=True, check=True)
        return [root / p for p in out.stdout.decode("utf-8", "replace").split("\0") if p]
    except (OSError, subprocess.CalledProcessError):
        files = []
        for p in root.rglob("*"):
            if p.is_file() and not (set(p.relative_to(root).parts) & SKIP_DIRS):
                files.append(p)
        return files


def mask(value: str) -> str:
    return f"{value[:6]}... ({len(value)} chars)"


def scan(root: Path) -> list[dict[str, object]]:
    findings: list[dict[str, object]] = []
    for f in candidate_files(root):
        if f.suffix.lower() not in TEXT_SUFFIXES or not f.is_file() or f.stat().st_size > 5_000_000:
            continue
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = f.relative_to(root).as_posix()
        for i, line in enumerate(text.splitlines(), 1):
            for name, rx in RULES:
                for m in rx.finditer(line):
                    if ALLOW.search(line):
                        continue
                    findings.append({"file": rel, "line": i, "rule": name, "preview": mask(m.group(0))})
        if f.name.startswith(".env"):
            for m in SECRET_SETTINGS.finditer(text):
                value = re.sub(r"\s+#.*$", "", m.group(2)).strip().strip("\"'")
                if not PLACEHOLDER.match(value) and not ALLOW.search(value):
                    lineno = text[: m.start()].count("\n") + 1
                    findings.append({"file": rel, "line": lineno, "rule": f"real value for {m.group(1)}",
                                     "preview": mask(value)})
    # one finding per (file, line)
    seen: set[tuple[object, object]] = set()
    unique = []
    for x in findings:
        k = (x["file"], x["line"])
        if k not in seen:
            seen.add(k)
            unique.append(x)
    return unique


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = ap.parse_args()
    found = scan(args.root)
    for x in found:
        print(f"{x['file']}:{x['line']}: {x['rule']}: {x['preview']}")
    print(f"{len(found)} secret(s) found" if found else "No secrets found in files that would be committed.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
