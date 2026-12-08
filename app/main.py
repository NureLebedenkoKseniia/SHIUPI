"""Точка входу: create_app(db_path) і маршрути (docs/api-contract.md).

Запуск: python -m uvicorn app.main:create_app --factory --host 127.0.0.1
"""

import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app import services
from app.database import init_db
from app.schemas import ApplicationCreate

DEFAULT_DB = os.environ.get("CAT_TRACKER_DB", "data/app.db")


def create_app(db_path: str = DEFAULT_DB) -> FastAPI:
    init_db(db_path)
    app = FastAPI(title="Cat Adoption Tracker", version="0.2.0")
    app.state.db_path = db_path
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

    @app.get("/applications/{app_id}")
    def get_application(app_id: int) -> dict:
        return services.get_application(db, app_id)

    return app
