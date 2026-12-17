from fastapi import Request

from assistant.container import Container


def get_c(request: Request) -> Container:
    """Use as `c: Container = Depends(get_c)` in a route."""
    return request.app.state.c
