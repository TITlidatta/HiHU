"""What a tool is. Write one with the @tool decorator:

    class AddArgs(ToolArgs):
        title: str

    @tool(AddArgs, risk="low")
    def create_task(ctx, args):
        "Create a task."            # the docstring is the description the model sees
        return ctx.c.tasks.create(...)
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ConfigDict


class ToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


@dataclass
class ToolContext:
    c: Any  # the Container: gives access to every service
    assistant: str
    run_id: str = ""
    write_mode: str = "auto"
    approvals: list[str] = field(default_factory=list)
    tainted: bool = False  # True once the run has seen text that tries to instruct the AI

    @property
    def actor(self) -> str:
        return f"agent:{self.assistant}"


@dataclass
class ToolSpec:
    name: str
    description: str
    args: type[BaseModel]
    handler: Callable[[ToolContext, Any], Any]
    risk: str = "read"  # read | low | high

    def to_def(self) -> dict:
        return {"name": self.name, "description": self.description, "input_schema": self.args.model_json_schema()}

    def summary(self, args: BaseModel) -> str:
        return f"{self.name} {args.model_dump_json(exclude_none=True)}"[:300]


def tool(args: type[BaseModel], risk: str = "read"):
    def wrap(fn) -> ToolSpec:
        return ToolSpec(fn.__name__, (fn.__doc__ or fn.__name__).strip(), args, fn, risk)
    return wrap


class NoArgs(ToolArgs):
    pass
