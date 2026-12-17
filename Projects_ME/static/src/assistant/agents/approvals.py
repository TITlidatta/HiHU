"""Approvals: a risky tool call is saved here instead of running. The user applies or rejects it."""

import json
from typing import Any

from pydantic import BaseModel

from assistant.agents.tools import ToolContext, ToolSpec
from assistant.core.errors import Conflict, NotFound
from assistant.database.models import Approval
from assistant.repositories.base import Repo, to_dict


class ApprovalService:
    def __init__(self, db, audit):
        self.repo = Repo(db, Approval)
        self.audit = audit

    def propose(self, ctx: ToolContext, spec: ToolSpec, args: BaseModel) -> dict:
        stored = args.model_dump(mode="json", exclude_unset=True)  # only what the model set
        apr = self.repo.add(assistant=ctx.assistant, tool=spec.name, args=stored, summary=spec.summary(args))
        ctx.approvals.append(apr.id)
        self.audit.record(ctx.actor, "approval.propose", apr.id, tool=spec.name)
        return to_dict(apr)

    def all(self, status: str | None = None) -> list[dict]:
        filters: dict[str, Any] = {"status": status} if status else {}
        return [to_dict(a) for a in self.repo.all(order_by=Approval.created_at.desc(), **filters)]

    def get(self, approval_id: str) -> dict:
        return to_dict(self.repo.get(approval_id))

    def apply(self, approval_id: str, container) -> dict:
        """Run the saved call once. Applying again returns the stored result."""
        apr = self.repo.get(approval_id)
        if apr.status == "applied":
            return to_dict(apr)
        if apr.status != "pending":
            raise Conflict(f"approval is {apr.status}")
        spec = container.agents.get(apr.assistant).tool(apr.tool)
        if spec is None:
            raise NotFound(f"tool {apr.tool} no longer exists")
        args = spec.args.model_validate(apr.args)  # validate again before running
        ctx = ToolContext(c=container, assistant=apr.assistant, write_mode="apply")
        result = spec.handler(ctx, args)
        self.audit.record("user", "approval.apply", approval_id)
        result = json.loads(json.dumps(result, default=str))  # make it storable as JSON
        return to_dict(self.repo.update(approval_id, status="applied", result=result))

    def reject(self, approval_id: str) -> dict:
        if self.repo.get(approval_id).status != "pending":
            raise Conflict("approval is not pending")
        self.audit.record("user", "approval.reject", approval_id)
        return to_dict(self.repo.update(approval_id, status="rejected"))
