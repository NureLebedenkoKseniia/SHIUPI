"""Точка входу: create_app(db_path) і маршрути (docs/api-contract.md).

Запуск: python -m uvicorn app.main:create_app --factory --host 127.0.0.1
"""

import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app import services, triage
from app.database import init_db
from app.schemas import (
    ApplicationCreate,
    CommentCreate,
    ContactsPatch,
    Group,
    Priority,
    PriorityChange,
    Status,
    StatusChange,
    Take,
)

DEFAULT_DB = os.environ.get("CAT_TRACKER_DB", "data/app.db")


def provider_from_env() -> triage.TextProvider | None:
    """CAT_TRACKER_PROVIDER: disabled (типово) або ollama:<модель>."""
    value = os.environ.get("CAT_TRACKER_PROVIDER", "disabled")
    if value.startswith("ollama:"):
        return triage.OllamaProvider(model=value.split(":", 1)[1])
    return None


def create_app(
    db_path: str = DEFAULT_DB, triage_service: triage.Triage | None = None
) -> FastAPI:
    init_db(db_path)
    triage_service = triage_service or triage.Triage(
        provider=provider_from_env(), mode=os.environ.get("CAT_TRACKER_TRIAGE_MODE", "basic")
    )
    app = FastAPI(title="Cat Adoption Tracker", version="0.2.0")
    app.state.db_path = db_path
    app.state.triage = triage_service
    db = db_path

    @app.exception_handler(services.DomainError)
    def domain_error(_: Request, exc: services.DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": {"code": exc.code, "message": exc.message}},
        )

    @app.exception_handler(Exception)
    def unexpected(_: Request, exc: Exception) -> JSONResponse:
        # Без traceback, SQL і локальних шляхів у відповіді (ЛР2, крок 4).
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/volunteers")
    def volunteers() -> list[dict]:
        return services.list_volunteers(db)

    @app.get("/cats")
    def cats() -> list[dict]:
        return services.list_cats(db)

    @app.post("/applications", status_code=201)
    def create_application(body: ApplicationCreate) -> dict:
        return services.create_application(db, body)

    @app.get("/applications")
    def list_applications(
        status: Status | None = None, priority: Priority | None = None, group: Group | None = None
    ) -> list[dict]:
        return services.list_applications(db, status, priority, group)

    @app.get("/applications/{app_id}")
    def get_application(app_id: int) -> dict:
        return services.get_application(db, app_id)

    @app.patch("/applications/{app_id}")
    def update_contacts(app_id: int, body: ContactsPatch) -> dict:
        return services.update_contacts(db, app_id, body.changes())

    @app.patch("/applications/{app_id}/status")
    def change_status(app_id: int, body: StatusChange) -> dict:
        return services.change_status(db, app_id, body.status, body.actor_id, body.reason)

    @app.post("/applications/{app_id}/take")
    def take(app_id: int, body: Take) -> dict:
        return services.take(db, app_id, body.actor_id)

    @app.patch("/applications/{app_id}/priority")
    def change_priority(app_id: int, body: PriorityChange) -> dict:
        return services.change_priority(db, app_id, body.priority, body.actor_id)

    @app.get("/applications/{app_id}/history")
    def history(app_id: int) -> list[dict]:
        return services.get_history(db, app_id)

    @app.post("/applications/{app_id}/comments", status_code=201)
    def add_comment(app_id: int, body: CommentCreate) -> dict:
        return services.add_comment(db, app_id, body.author_id, body.text)

    @app.get("/applications/{app_id}/comments")
    def comments(app_id: int) -> list[dict]:
        return services.list_comments(db, app_id)

    @app.post("/applications/{app_id}/triage")
    def triage_application(app_id: int) -> dict:
        # 404 перевіряється до будь-якого звернення до провайдера; заявка не змінюється.
        application = services.get_application(db, app_id)
        result, _meta = triage_service.run(application["applicant_comment"])
        return {"application_id": app_id, **result}

    return app
