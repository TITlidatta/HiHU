from typing import Literal

Priority = Literal["low", "medium", "high", "urgent"]
PRIORITY_RANK = {"urgent": 0, "high": 1, "medium": 2, "low": 3}

Risk = Literal["read", "low", "high"]
WriteMode = Literal["auto", "propose", "apply", "dry_run"]
