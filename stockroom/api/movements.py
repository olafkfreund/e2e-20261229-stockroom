"""Stock movement endpoints: record a change (idempotent) and list history."""

from __future__ import annotations

import sqlite3
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, Query, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from .. import movements
from ..schemas import Movement, MovementCreate
from . import get_conn

router = APIRouter(prefix="/api", tags=["movements"])


@router.post(
    "/parts/{sku}/movements",
    response_model=Movement,
    status_code=status.HTTP_201_CREATED,
    responses={status.HTTP_200_OK: {"model": Movement, "description": "Idempotent replay"}},
)
def create_movement(
    sku: str,
    data: MovementCreate,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    conn: sqlite3.Connection = Depends(get_conn),
) -> JSONResponse:
    movement, created = movements.record_movement(conn, sku, data, idempotency_key)
    return JSONResponse(
        status_code=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        content=jsonable_encoder(movement),
    )


@router.get("/parts/{sku}/movements", response_model=List[Movement])
def list_movements(
    sku: str,
    limit: int = Query(50, ge=1, le=100),
    conn: sqlite3.Connection = Depends(get_conn),
) -> List[Movement]:
    return movements.list_movements(conn, sku, limit)
