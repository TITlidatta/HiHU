"""Assistants, /ask, conversations, approvals, profile and memories."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from assistant.agents.supervisor import ask as supervisor_ask
from assistant.api.deps import get_c
from assistant.domain.schemas import ChatIn

router = APIRouter(tags=["assistants"])


class AskIn(ChatIn):
    assistants: list[str] | None = None


class MemoryIn(BaseModel):
    subject: str
    predicate: str
    value: str


@router.get("/assistants")
def list_assistants(c=Depends(get_c)):
    return [a.describe() for a in c.agents.all()]


@router.post("/assistants/{name}/chat")
def chat(name: str, body: ChatIn, c=Depends(get_c)):
    agent = c.agents.get(name)
    return c.runner.run(agent, body.message, conversation_id=body.conversation_id,
                        write_mode=body.write_mode).to_dict()


@router.post("/ask")
def ask(body: AskIn, c=Depends(get_c)):
    return supervisor_ask(c, body.message, body.conversation_id, body.assistants, body.write_mode)


@router.get("/conversations")
def conversations(c=Depends(get_c)):
    return c.conversations.all()


@router.get("/conversations/{cid}/messages")
def messages(cid: str, c=Depends(get_c)):
    return c.conversations.messages(cid)


@router.delete("/conversations/{cid}", status_code=204)
def delete_conversation(cid: str, c=Depends(get_c)):
    c.conversations.delete(cid)


@router.get("/approvals")
def approvals(status: str | None = None, c=Depends(get_c)):
    return c.approvals.all(status)


@router.get("/approvals/{aid}")
def get_approval(aid: str, c=Depends(get_c)):
    return c.approvals.get(aid)


@router.post("/approvals/{aid}/apply")
def apply(aid: str, c=Depends(get_c)):
    return c.approvals.apply(aid, c)


@router.post("/approvals/{aid}/reject")
def reject(aid: str, c=Depends(get_c)):
    return c.approvals.reject(aid)


@router.get("/profile")
def get_profile(c=Depends(get_c)):
    return c.profile.get()


@router.patch("/profile")
def update_profile(body: dict, c=Depends(get_c)):
    return c.profile.update(**body)


@router.get("/memories")
def memories(status: str = "active", c=Depends(get_c)):
    return c.memory.all(status)


@router.post("/memories", status_code=201)
def add_memory(body: MemoryIn, c=Depends(get_c)):
    return c.memory.remember(body.subject, body.predicate, body.value)


@router.delete("/memories/{mid}", status_code=204)
def delete_memory(mid: str, erase: bool = False, c=Depends(get_c)):
    if erase:
        c.memory.erase(mid)  # gone for good
    else:
        c.memory.forget(mid)  # kept, marked "forgotten"
