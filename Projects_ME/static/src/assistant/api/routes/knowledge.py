from fastapi import APIRouter, Depends
from pydantic import BaseModel

from assistant.api.deps import get_c
from assistant.evaluation.retrieval_eval import evaluate

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


class IndexIn(BaseModel):
    workspace: str
    folder: str = ""


class SearchIn(BaseModel):
    query: str
    k: int = 5
    workspace: str | None = None


class EvalIn(BaseModel):
    cases: list[dict]
    k: int = 5


@router.post("/index", status_code=202)
def index(body: IndexIn, c=Depends(get_c)):
    """Indexing can be slow, so it runs as a background job."""
    return c.jobs.enqueue("knowledge.index", body.model_dump())


@router.get("/documents")
def documents(c=Depends(get_c)):
    return c.retriever.documents()


@router.get("/documents/{doc_id}")
def document(doc_id: str, c=Depends(get_c)):
    return {"id": doc_id, "text": c.retriever.read(doc_id)}


@router.get("/versions")
def versions(c=Depends(get_c)):
    """Documents that exist in several versions, with the current one."""
    return c.retriever.versions()


@router.post("/search")
def search(body: SearchIn, c=Depends(get_c)):
    return c.retriever.search(body.query, body.k, body.workspace)


@router.post("/eval")
def run_eval(body: EvalIn, c=Depends(get_c)):
    return evaluate(c.retriever, body.cases, body.k)
