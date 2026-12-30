"""Domain errors and their mapping to JSON HTTP responses."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


class StockroomError(Exception):
    status_code = 500

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class NotFoundError(StockroomError):
    status_code = 404


class ConflictError(StockroomError):
    status_code = 409


class ImportValidationError(StockroomError):
    status_code = 422


class UnsupportedMediaTypeError(StockroomError):
    status_code = 415


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(StockroomError)
    async def _stockroom_handler(request: Request, exc: StockroomError):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def _unhandled_handler(request: Request, exc: Exception):
        logger.exception("Unhandled error", exc_info=exc)
        return JSONResponse({"detail": "Internal server error"}, status_code=500)
