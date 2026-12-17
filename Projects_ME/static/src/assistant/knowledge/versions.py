"""Spot several versions of the same document, and say which one is current.

Files in the same folder whose names match after removing version words are versions
of one document:  alpha-charter-v1.md / alpha-charter-v2.docx,
leave-policy-2025.txt / leave-policy-2026.pdf, report-final.md / report-final-copy.md.

The current one is chosen by, in order: not a "copy", highest vN, latest year,
most "final" words, newest file date.
"""

import re
from collections import defaultdict
from pathlib import PurePosixPath

VERSION_SUFFIX = re.compile(r"[-_ ]+(v\d+|final|copy|draft|latest|old|new|\d{4}(-\d{2}){0,2})$", re.IGNORECASE)


def base_name(path: str) -> str:
    p = PurePosixPath(path)
    stem = p.stem.lower()
    while (shorter := VERSION_SUFFIX.sub("", stem)) != stem:
        stem = shorter
    return f"{p.parent}/{stem}"


def _rank(doc: dict) -> tuple:
    stem = PurePosixPath(doc["path"]).stem.lower()
    versions = [int(v) for v in re.findall(r"(?<![a-z])v(\d+)", stem)]
    years = [int(y) for y in re.findall(r"(?<!\d)(20\d\d)(?!\d)", stem)]
    return ("copy" not in stem, max(versions, default=0), max(years, default=0), stem.count("final"),
            doc.get("modified_at") or "")


def version_groups(documents: list[dict]) -> list[dict]:
    """[{"current": path, "older": [paths]}] for every document that has more than one version."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for doc in documents:
        groups[base_name(doc["path"])].append(doc)
    out = []
    for docs in groups.values():
        if len(docs) > 1:
            docs = sorted(docs, key=_rank, reverse=True)
            out.append({"current": docs[0]["path"], "older": [d["path"] for d in docs[1:]]})
    return out


def current_version_of(documents: list[dict]) -> dict[str, str]:
    """Map each OUTDATED path to the path of its current version."""
    return {old: g["current"] for g in version_groups(documents) for old in g["older"]}
