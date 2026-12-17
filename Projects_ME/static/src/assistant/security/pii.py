"""Replace emails and phone numbers with placeholders before text goes to the model,
and put the real values back in the model's answer."""

import re

PATTERNS = {
    "EMAIL": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    # "+91 98765 43210" or "555-123-4567" (but not dates like 2026-03-05)
    "PHONE": re.compile(r"\+\d[\d\s-]{7,}\d|\b\d{3}[\s-]?\d{3}[\s-]?\d{4}\b"),
}


class Pseudonymizer:
    def __init__(self):
        self.to_real: dict[str, str] = {}
        self.to_fake: dict[str, str] = {}

    def _placeholder(self, kind: str, real: str) -> str:
        if real not in self.to_fake:
            count = sum(1 for k in self.to_real if k.startswith(f"[[{kind}_")) + 1
            fake = f"[[{kind}_{count}]]"
            self.to_fake[real], self.to_real[fake] = fake, real
        return self.to_fake[real]

    def mask(self, value):
        """Works on strings, lists and dicts (recursively)."""
        if isinstance(value, str):
            for kind, pattern in PATTERNS.items():
                value = pattern.sub(lambda m, k=kind: self._placeholder(k, m.group()), value)  # type: ignore[misc]
            return value
        if isinstance(value, list):
            return [self.mask(v) for v in value]
        if isinstance(value, dict):
            return {k: self.mask(v) for k, v in value.items()}
        return value

    def unmask(self, value):
        if isinstance(value, str):
            for fake, real in self.to_real.items():
                value = value.replace(fake, real)
            return value
        if isinstance(value, list):
            return [self.unmask(v) for v in value]
        if isinstance(value, dict):
            return {k: self.unmask(v) for k, v in value.items()}
        return value
