"""Decide what happens when an assistant wants to use a tool.

            read     low-risk write   high-risk write
auto        run      run              ask approval
propose     run      ask approval     ask approval
apply       run      run              run
dry_run     run      preview only     preview only
Blocked tools are always denied. A "tainted" run (it read text that tries to instruct the AI)
needs approval for every write, even in apply mode.
"""

from typing import Literal

Decision = Literal["allow", "approve", "preview", "deny"]


def decide(risk: str, mode: str, tool: str = "", blocked: set[str] | frozenset = frozenset(),
           tainted: bool = False) -> Decision:
    if tool in blocked:
        return "deny"
    if risk == "read":
        return "allow"
    if mode == "dry_run":
        return "preview"
    if tainted:
        return "approve"
    if mode == "apply":
        return "allow"
    if mode == "propose" or risk == "high":
        return "approve"
    return "allow"
