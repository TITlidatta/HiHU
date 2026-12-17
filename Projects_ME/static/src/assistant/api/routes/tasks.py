from fastapi import APIRouter, Depends

from assistant.api.deps import get_c
from assistant.domain.schemas import TaskIn, TaskUpdate

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("")
def list_tasks(status: str | None = None, c=Depends(get_c)):
    return c.tasks.all(status=status)


@router.post("", status_code=201)
def create_task(body: TaskIn, c=Depends(get_c)):
    return c.tasks.create(body)


@router.get("/prioritized")
def prioritized(c=Depends(get_c)):
    return c.tasks.prioritized()


@router.get("/{task_id}")
def get_task(task_id: str, c=Depends(get_c)):
    return c.tasks.get(task_id)


@router.patch("/{task_id}")
def update_task(task_id: str, body: TaskUpdate, c=Depends(get_c)):
    return c.tasks.update(task_id, body)


@router.delete("/{task_id}", status_code=204)
def delete_task(task_id: str, c=Depends(get_c)):
    c.tasks.delete(task_id)


@router.post("/{task_id}/complete")
def complete(task_id: str, c=Depends(get_c)):
    return c.tasks.complete(task_id)


@router.post("/{task_id}/reopen")
def reopen(task_id: str, c=Depends(get_c)):
    return c.tasks.reopen(task_id)


@router.post("/{task_id}/undelete")
def undelete(task_id: str, c=Depends(get_c)):
    return c.tasks.undelete(task_id)
