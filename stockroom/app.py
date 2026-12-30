"""FastAPI application factory."""

from __future__ import annotations

from fastapi import FastAPI

from . import db
from .api import movements as movements_api
from .api import parts as parts_api
from .errors import register_error_handlers


def create_app(db_path: str = "stockroom.db") -> FastAPI:
    """Build the Stockroom API bound to the SQLite database at ``db_path``.

    The database file and schema are created immediately if missing.
    """
    db.init_db(db_path)

    app = FastAPI(title="Stockroom", version="1.0.0")
    app.state.db_path = db_path
    register_error_handlers(app)

    @app.get("/health", tags=["health"])
    def health() -> dict:
        return {"status": "ok"}

    app.include_router(parts_api.router)
    app.include_router(movements_api.router)
    return app
