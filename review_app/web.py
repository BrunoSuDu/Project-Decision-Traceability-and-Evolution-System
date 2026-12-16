"""Local Web/API for B's candidate review flow."""

import logging
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .contracts import ErrorEnvelope, ReviewInput
from .database import initialize, make_engine
from .integrations import (AttemptPage, QuestionInput, RetryInput, Services, SyncInput,
                           TaskAction, TaskDetail, TaskPage, answer_question, read_coverage)
from .projections import GRAPH_DEFAULT_LIMIT, GRAPH_MAX_LIMIT, timeline, timeline_graph
from .storage import DomainError, Store


@dataclass(frozen=True)
class Settings:
    database_url: str
    reviewer_id: str = "local-reviewer"
    reviewer_name: str = "Local reviewer"

    @classmethod
    def from_env(cls):
        url = os.environ.get("DATABASE_URL")
        if not url:
            raise RuntimeError("Set DATABASE_URL, or use 'python -m review_app demo' for the isolated local demo")
        return cls(url, os.environ.get("REVIEWER_ID", "local-reviewer"),
                   os.environ.get("REVIEWER_NAME", "Local reviewer"))


def create_app(settings: Settings, services: Services | None = None):
    services = services or Services()
    engine = make_engine(settings.database_url)
    store = Store(engine)

    @asynccontextmanager
    async def lifespan(app):
        initialize(engine)
        yield
        engine.dispose()

    app = FastAPI(title="Decision Ledger review API", version="0.1.0", lifespan=lifespan,
                  docs_url=None, redoc_url=None, responses={
                      status: {"model": ErrorEnvelope, "description": description} for status, description in {
                          400: "Invalid request fields or cursor", 404: "Requested stored identity not found",
                          409: "State, version or immutable identity conflict", 502: "Invalid adapter output or references",
                          503: "Storage or integration dependency unavailable",
                      }.items()})
    app.state.store, app.state.settings, app.state.services = store, settings, services

    def openapi():
        if app.openapi_schema is None:
            schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
            for path in schema["paths"].values():
                for operation in path.values():
                    if isinstance(operation, dict):
                        operation.get("responses", {}).pop("422", None)
            app.openapi_schema = schema
        return app.openapi_schema
    app.openapi = openapi
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    def success(request, data, **meta):
        return {"data": data, "meta": {"contract_version": "0.1", "request_id": request.state.request_id, **meta}}

    def error(request, code, message, status, **details):
        return JSONResponse(status_code=status, content={"error": {"code": code, "message": message,
                            "details": details, "correlation_id": request.state.request_id}})

    @app.middleware("http")
    async def local_boundary(request, call_next):
        request.state.request_id = str(uuid4())
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin")
            if (request.headers.get("sec-fetch-site") == "cross-site"
                    or origin and (urlsplit(origin).netloc != request.url.netloc or urlsplit(origin).scheme != request.url.scheme)):
                return error(request, "cross_origin_write", "Review actions must come from this local application", 403)
            length = request.headers.get("content-length", "0")
            if length.isdigit() and int(length) > 131072:
                return error(request, "request_too_large", "The review request is too large", 413)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
        return response

    @app.exception_handler(DomainError)
    async def domain_error(request, exc):
        return error(request, exc.code, exc.message, exc.status, **exc.details)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        details = [{"field": ".".join(str(part) for part in item["loc"]), "message": item["msg"]} for item in exc.errors()]
        return error(request, "invalid_request", "Check the highlighted request fields", 400, fields=details)

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request, exc):
        logging.getLogger(__name__).error("Storage operation failed; correlation=%s", request.state.request_id)
        return error(request, "storage_unavailable", "Stored records are temporarily unavailable. Your review was not confirmed.", 503)

    @app.get("/health")
    def health(request: Request):
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return success(request, {"status": "ok", "storage_adapter": engine.dialect.name})

    @app.get("/api/v1/workspace")
    def workspace(request: Request):
        return success(request, {**store.workspace(), "reviewer": {"id": settings.reviewer_id,
                            "name": settings.reviewer_name, "identity_assurance": "declared_demo"},
                            "services": {"answers_connected": services.answerer is not None,
                                         "tasks_connected": services.tasks is not None,
                                         "configuration_reference": services.configuration_reference}})

    def dependency_call(operation, model):
        try:
            return model.model_validate(operation()).model_dump()
        except DomainError:
            raise
        except Exception as exc:
            raise DomainError("task_service_unavailable", "The task service did not return a valid response. Reload its saved state before retrying an action.", 503) from exc

    def tasks_service():
        if services.tasks is None:
            raise DomainError("task_service_not_connected", "C's task service is not connected. No task was started by this request.", 503)
        return services.tasks

    @app.get("/api/v1/coverage")
    def coverage(request: Request):
        try:
            return success(request, read_coverage(store, services))
        except SQLAlchemyError:
            raise
        except Exception as exc:
            raise DomainError("coverage_unavailable", "Source coverage could not be read; its current state is unknown.", 503) from exc

    @app.get("/api/v1/timeline")
    def timeline_page(request: Request, limit: int = Query(25, ge=1, le=100), cursor: str | None = Query(None, max_length=1024)):
        page = timeline(store, limit, cursor)
        return success(request, page["items"], next_cursor=page["next_cursor"], time_notice=page["time_notice"])

    @app.get("/api/v1/timeline/graph")
    def timeline_graph_view(request: Request, limit: int = Query(GRAPH_DEFAULT_LIMIT, ge=1, le=GRAPH_MAX_LIMIT)):
        return success(request, timeline_graph(store, limit))

    @app.post("/api/v1/questions")
    def question(command: QuestionInput, request: Request):
        try:
            return success(request, answer_question(store, services, command.question))
        except (DomainError, SQLAlchemyError):
            raise
        except Exception as exc:
            raise DomainError("coverage_unavailable", "The approved context or coverage could not be read. Try again later.", 503) from exc

    @app.get("/api/v1/tasks")
    def tasks(request: Request, limit: int = Query(25, ge=1, le=100), cursor: str | None = Query(None, max_length=1024)):
        service = tasks_service()
        page = dependency_call(lambda: service.list(limit, cursor), TaskPage)
        if len(page["items"]) > limit:
            raise DomainError("invalid_task_page", "The task service exceeded the requested page size", 502)
        return success(request, page["items"], next_cursor=page["next_cursor"])

    @app.post("/api/v1/tasks/sync")
    def sync(command: SyncInput, request: Request):
        service = tasks_service()
        if not services.configuration_reference or command.configuration_reference != services.configuration_reference:
            raise DomainError("unknown_configuration", "Use the source configuration selected for this application", 400)
        result = dependency_call(lambda: service.sync(command), TaskAction)
        return JSONResponse(status_code=202 if result["outcome"] in {"queued", "already_active"} else 200,
                            content=success(request, result))

    @app.get("/api/v1/tasks/{task_id}")
    def task_detail(task_id: str, request: Request):
        service = tasks_service()
        result = dependency_call(lambda: service.detail(task_id), TaskDetail)
        if result["id"] != task_id:
            raise DomainError("invalid_task_identity", "The task service returned another task", 502)
        return success(request, result)

    @app.get("/api/v1/tasks/{task_id}/attempts")
    def attempts(task_id: str, request: Request, before_number: int | None = Query(None, ge=2)):
        service = tasks_service()
        return success(request, dependency_call(lambda: service.attempts(task_id, before_number), AttemptPage))

    @app.post("/api/v1/tasks/{task_id}/retry")
    def retry(task_id: str, command: RetryInput, request: Request):
        service = tasks_service()
        result = dependency_call(lambda: service.retry(task_id, command), TaskAction)
        if result["outcome"] not in {"queued", "already_active"} or result["task_id"] != task_id:
            raise DomainError("invalid_retry_result", "The retry result did not identify the requested task", 502)
        return JSONResponse(status_code=202, content=success(request, result))

    @app.get("/api/v1/candidates")
    def candidates(request: Request, state: Literal["all", "pending", "approved", "rejected"] = "all",
                   limit: int = Query(25, ge=1, le=100), cursor: str | None = Query(None, max_length=1024)):
        page = store.list_candidates(state, limit, cursor)
        return success(request, page["items"], next_cursor=page["next_cursor"])

    @app.get("/api/v1/history")
    def history(request: Request, limit: int = Query(25, ge=1, le=100), cursor: str | None = Query(None, max_length=1024)):
        page = store.list_candidates("approved", limit, cursor)
        return success(request, page["items"], next_cursor=page["next_cursor"])

    @app.get("/api/v1/candidates/{candidate_id}")
    def detail(candidate_id: str, request: Request):
        return success(request, store.candidate(candidate_id))

    @app.get("/api/v1/candidates/{candidate_id}/reviews")
    def reviews(candidate_id: str, request: Request, before_version: int | None = Query(None, ge=2)):
        return success(request, store.review_page(candidate_id, before_version))

    @app.get("/api/v1/evidence/{evidence_id}")
    def evidence(evidence_id: str, request: Request):
        return success(request, store.evidence(evidence_id))

    @app.post("/api/v1/candidates/{candidate_id}/reviews")
    def review(candidate_id: str, command: ReviewInput, request: Request):
        return success(request, store.review(candidate_id, command, settings.reviewer_id, settings.reviewer_name))

    static = Path(__file__).parent / "static"
    app.mount("/static", StaticFiles(directory=static), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(static / "index.html")

    @app.get("/docs", include_in_schema=False)
    def docs():
        # Keep the reference accessible offline under the application's self-only
        # resource policy; Swagger's default external CDN assets cannot load here.
        return RedirectResponse("/openapi.json")

    return app
