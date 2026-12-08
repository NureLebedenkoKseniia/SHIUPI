"""Точка входу: create_app(db_path) і маршрути (docs/api-contract.md).

Запуск: python -m uvicorn app.main:create_app --factory --host 127.0.0.1
"""

import os

from fastapi import FastAPI

from app.database import init_db

DEFAULT_DB = os.environ.get("CAT_TRACKER_DB", "data/app.db")


def create_app(db_path: str = DEFAULT_DB) -> FastAPI:
    init_db(db_path)
    app = FastAPI(title="Cat Adoption Tracker", version="0.2.0")
    app.state.db_path = db_path

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    return app

