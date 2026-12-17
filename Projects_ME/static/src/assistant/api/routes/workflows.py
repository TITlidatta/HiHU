from fastapi import APIRouter, Body, Depends

from assistant.api.deps import get_c
from assistant.repositories.base import to_dict
from assistant.workflows.actions import ACTIONS
from assistant.workflows.engine import validate

router = APIRouter(prefix="/workflows", tags=["workflows"])


@router.get("")
def list_workflows(c=Depends(get_c)):
    return c.workflows.all()


@router.get("/actions")
def actions():
    return {name: a.args.model_json_schema() for name, a in ACTIONS.items()}


@router.post("/validate")
def check(definition: dict = Body(...)):
    return {"errors": validate(definition)}


@router.post("", status_code=201)
def save(definition: dict = Body(...), c=Depends(get_c)):
    return c.workflows.save(definition)


@router.get("/{name}")
def get(name: str, c=Depends(get_c)):
    return to_dict(c.workflows.get(name))


@router.delete("/{name}", status_code=204)
def delete(name: str, c=Depends(get_c)):
    c.workflows.delete(name)


@router.post("/{name}/approve")
def approve(name: str, c=Depends(get_c)):
    return c.workflows.approve(name)


@router.post("/{name}/simulate")
def simulate(name: str, inputs: dict = Body(default={}), c=Depends(get_c)):
    return c.workflows.simulate(name, inputs)


@router.post("/{name}/run")
def run(name: str, inputs: dict = Body(default={}), c=Depends(get_c)):
    return c.workflows.run(name, inputs)


@router.get("/{name}/runs")
def runs(name: str, c=Depends(get_c)):
    return c.workflows.run_history(name)
