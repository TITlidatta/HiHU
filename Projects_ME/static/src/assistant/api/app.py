"""FastAPI app: token check, loopback-only Host check, one JSON error shape, all routes."""

import secrets

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from assistant.api.routes import assistants, events, files, graphs, jobs, knowledge, notes, system, tasks, workflows
from assistant.container import Container
from assistant.core.errors import AppError

PUBLIC_PATHS = {"/v1/health", "/docs", "/openapi.json"}
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]", "testserver"}


def error(status: int, code: str, message: str, details: dict | None = None) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message, "details": details or {}}}, status_code=status)


def create_app(container: Container | None = None) -> FastAPI:
    app = FastAPI(title="Local Desktop Assistant", version="0.2.0")
    app.state.c = container or Container()
    token = app.state.c.settings.api_token
    if not token:
        raise RuntimeError("Set LDA_API_TOKEN before starting the API (lda token generate)")

    @app.middleware("http")
    async def guard(request: Request, call_next):
        host = request.headers.get("host", "").rsplit(":", 1)[0]
        if host not in LOOPBACK_HOSTS:  # blocks DNS-rebinding from web pages
            return error(403, "bad_host", "Only local requests are allowed")
        if request.url.path not in PUBLIC_PATHS:
            sent = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
            if not secrets.compare_digest(sent.encode(), token.encode()):
                return error(401, "unauthorized", "Missing or wrong API token")
        return await call_next(request)

    @app.exception_handler(AppError)
    async def app_error(_req, exc: AppError):
        return error(exc.status, exc.code, exc.message, exc.details)

    @app.exception_handler(ValueError)
    async def value_error(_req, exc: ValueError):
        return error(422, "invalid", str(exc))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_req, exc: RequestValidationError):
        # "ctx" can hold Python exception objects, which are not JSON; leave it out
        errors = [{k: v for k, v in e.items() if k != "ctx"} for e in exc.errors()]
        return error(422, "validation_error", "Invalid request", {"errors": errors})

    for module in (system, tasks, events, notes, files, assistants, knowledge, jobs, graphs, workflows):
        app.include_router(module.router, prefix="/v1")
    return app
