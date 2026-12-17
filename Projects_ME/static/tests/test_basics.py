import pytest

from assistant.core.errors import Forbidden
from assistant.knowledge.chunking import chunk_text
from assistant.safety.policy import decide
from assistant.security.pii import Pseudonymizer
from assistant.security.workspace import resolve


def test_pii_mask_and_unmask():
    p = Pseudonymizer()
    masked = p.mask({"text": "Mail meera@example.com or call +91 98765 43210 on 2026-03-05"})
    assert "meera@example.com" not in masked["text"] and "[[EMAIL_1]]" in masked["text"]
    assert "[[PHONE_1]]" in masked["text"] and "2026-03-05" in masked["text"]
    assert p.unmask(masked) == {"text": "Mail meera@example.com or call +91 98765 43210 on 2026-03-05"}
    assert p.mask("again meera@example.com") == "again [[EMAIL_1]]"  # same value, same placeholder


@pytest.mark.parametrize("path", ["../outside.txt", "/etc/passwd", "a/../../x"])
def test_workspace_boundary(tmp_path, path):
    with pytest.raises(Forbidden):
        resolve({"main": str(tmp_path)}, "main", path)


@pytest.mark.parametrize("risk,mode,expected", [
    ("read", "propose", "allow"), ("low", "auto", "allow"), ("high", "auto", "approve"),
    ("low", "propose", "approve"), ("high", "apply", "allow"), ("low", "dry_run", "preview"),
])
def test_policy(risk, mode, expected):
    assert decide(risk, mode) == expected


def test_policy_blocked_tool_is_denied():
    assert decide("read", "apply", "search", {"search"}) == "deny"


def test_chunking_keeps_all_text_and_limits_size():
    text = "\n\n".join(f"Paragraph {i} " + "word " * 50 for i in range(30))
    chunks = chunk_text(text, size=500, overlap=50)
    assert all(len(ch) <= 500 + 50 + 2 for ch in chunks)
    assert all(f"Paragraph {i} " in "".join(chunks) for i in range(30))
