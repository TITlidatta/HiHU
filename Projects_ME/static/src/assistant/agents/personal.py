"""The 'general' (read-only Q&A) and 'personalized' (remembers you) assistants."""

from assistant.agents.base import AgentDef
from assistant.agents.common import READ_TOOLS, IdArgs
from assistant.agents.tools import NoArgs, ToolArgs, tool
from assistant.memory.profile import profile_prompt


class RememberArgs(ToolArgs):
    subject: str
    predicate: str
    value: str


class ProfileArgs(ToolArgs):
    name: str | None = None
    role: str | None = None
    work_start: int | None = None
    work_end: int | None = None
    tone: str | None = None


@tool(RememberArgs, risk="low")
def remember(ctx, args):
    """Save a fact about the user, e.g. subject='Meera', predicate='birthday', value='12 May'."""
    return ctx.c.memory.remember(args.subject, args.predicate, args.value, source="conversation")


@tool(NoArgs)
def list_memories(ctx, args):
    """Everything remembered about the user."""
    return ctx.c.memory.all()


@tool(IdArgs, risk="high")
def forget(ctx, args):
    """Forget one memory by id."""
    ctx.c.memory.forget(args.id)
    return {"forgotten": args.id}


@tool(ProfileArgs, risk="low")
def update_profile(ctx, args):
    """Update the user's profile (name, role, working hours, tone)."""
    return ctx.c.profile.update(**args.model_dump(exclude_none=True)).model_dump()


def _context(c) -> str:
    return profile_prompt(c.profile.get()) + "\n" + c.memory.as_prompt()


GENERAL = AgentDef(
    name="general", title="General", description="Read-only questions about tasks, notes and calendar.",
    instructions="Answer questions about the user's tasks, notes and calendar. You cannot change anything.",
    tools=READ_TOOLS,
)

PERSONALIZED = AgentDef(
    name="personalized", title="Personal", description="Uses your profile and memories; remembers what you say.",
    instructions=("You know the user personally. Remember useful facts they tell you. "
                  "Do not store passwords or sensitive data unless they ask."),
    tools=[remember, list_memories, forget, update_profile, *READ_TOOLS],
    context=_context,
)
