from fastapi import APIRouter, Body, Depends

from assistant.api.deps import get_c

router = APIRouter(prefix="/files", tags=["files"])


@router.get("/workspaces")
def workspaces(c=Depends(get_c)):
    return c.files.list_workspaces()


@router.get("/{ws}/list")
def list_folder(ws: str, path: str = "", c=Depends(get_c)):
    return c.files.all(ws, path)


@router.get("/{ws}/read")
def read(ws: str, path: str, c=Depends(get_c)):
    return {"path": path, "content": c.files.read(ws, path)}


@router.put("/{ws}/write")
def write(ws: str, path: str, content: str = Body(embed=True), c=Depends(get_c)):
    return c.files.write(ws, path, content)


@router.delete("/{ws}", status_code=204)
def delete(ws: str, path: str, c=Depends(get_c)):
    c.files.delete(ws, path)


@router.get("/{ws}/search")
def search(ws: str, q: str, c=Depends(get_c)):
    return c.files.search(ws, q)
