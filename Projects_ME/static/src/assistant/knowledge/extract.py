"""Get plain text out of a file. Unknown or broken files return None (they are skipped)."""

import csv
from pathlib import Path

TEXT_TYPES = {".txt", ".md", ".json", ".html", ".ics"}
SUPPORTED = TEXT_TYPES | {".csv", ".pdf", ".docx", ".xlsx"}


def extract_text(path: Path) -> str | None:
    suffix = path.suffix.lower()
    try:
        if suffix in TEXT_TYPES:
            return path.read_text(encoding="utf-8", errors="replace")
        if suffix == ".csv":
            with path.open(encoding="utf-8", errors="replace", newline="") as f:
                return "\n".join(", ".join(row) for row in csv.reader(f))
        if suffix == ".pdf":
            from pypdf import PdfReader

            return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
        if suffix == ".docx":
            import docx

            return "\n".join(p.text for p in docx.Document(str(path)).paragraphs)
        if suffix == ".xlsx":
            from openpyxl import load_workbook

            rows = []
            for sheet in load_workbook(path, read_only=True, data_only=True).worksheets:
                for row in sheet.iter_rows(values_only=True):
                    rows.append(", ".join("" if cell is None else str(cell) for cell in row))
            return "\n".join(rows)
    except Exception:
        return None  # corrupt, encrypted or mislabelled file
    return None
