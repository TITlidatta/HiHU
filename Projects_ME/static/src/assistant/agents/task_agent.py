"""Task assistant: find, create, update, complete and prioritise tasks."""

from assistant.agents.base import AgentDef
from assistant.agents.common import IdArgs, get_briefing, list_tasks, search
from assistant.agents.tools import NoArgs, tool
from assistant.domain.schemas import TaskIn, TaskUpdate


class CreateTaskArgs(TaskIn):
    subtasks: list[str] = []


class UpdateTaskArgs(TaskUpdate):
    id: str


@tool(IdArgs)
def get_task(ctx, args):
    """Get one task by id."""
    return ctx.c.tasks.get(args.id)


@tool(CreateTaskArgs, risk="low")
def create_task(ctx, args):
    """Create a task, optionally with subtasks (titles)."""
    task = ctx.c.tasks.create(TaskIn(**args.model_dump(exclude={"subtasks"})), actor=ctx.actor)
    task["subtasks"] = [ctx.c.tasks.create(TaskIn(title=t, parent_id=task["id"]), actor=ctx.actor)
                        for t in args.subtasks]
    return task


@tool(UpdateTaskArgs, risk="low")
def update_task(ctx, args):
    """Change a task's title, notes, priority or due date."""
    changes = TaskUpdate(**args.model_dump(exclude={"id"}, exclude_unset=True))
    return ctx.c.tasks.update(args.id, changes, actor=ctx.actor)


@tool(IdArgs, risk="low")
def complete_task(ctx, args):
    """Mark a task as done."""
    return ctx.c.tasks.complete(args.id, actor=ctx.actor)


@tool(NoArgs)
def prioritize_tasks(ctx, args):
    """Open tasks ordered: overdue first, then priority, then due date."""
    return ctx.c.tasks.prioritized()


AGENT = AgentDef(
    name="task", title="Tasks", description="Find, create, update, complete and prioritise tasks.",
    instructions="You manage the user's to-do list. Look tasks up before changing them.",
    tools=[search, list_tasks, get_task, create_task, update_task, complete_task, prioritize_tasks, get_briefing],
)
