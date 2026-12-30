"""Part catalogue endpoints: create, list, read, reorder report and CSV import."""

from __future__ import annotations

import sqlite3
from typing import List

from fastapi import APIRouter, Depends, Request, status
from fastapi.concurrency import run_in_threadpool

from .. import inventory
from ..errors import ImportValidationError, UnsupportedMediaTypeError
from ..schemas import ImportResult, Part, PartCreate, ReorderItem
from . import get_conn

router = APIRouter(prefix="/api", tags=["parts"])


@router.post("/parts", response_model=Part, status_code=status.HTTP_201_CREATED)
def create_part(data: PartCreate, conn: sqlite3.Connection = Depends(get_conn)) -> Part:
    return inventory.create_part(conn, data)


@router.get("/parts", response_model=List[Part])
def list_parts(conn: sqlite3.Connection = Depends(get_conn)) -> List[Part]:
    return inventory.list_parts(conn)


@router.get("/parts/{sku}", response_model=Part)
def get_part(sku: str, conn: sqlite3.Connection = Depends(get_conn)) -> Part:
    return inventory.get_part(conn, sku)


@router.get("/reorder", response_model=List[ReorderItem])
def reorder_list(conn: sqlite3.Connection = Depends(get_conn)) -> List[ReorderItem]:
    return inventory.reorder_list(conn)


@router.post("/import", response_model=ImportResult)
async def import_parts(
    request: Request, conn: sqlite3.Connection = Depends(get_conn)
) -> ImportResult:
    content_type = request.headers.get("content-type", "")
    if not content_type.strip().lower().startswith("text/csv"):
        raise UnsupportedMediaTypeError("Content-Type must be text/csv")
    body = await request.body()
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        raise ImportValidationError("CSV body must be UTF-8 encoded text") from None
    return await run_in_threadpool(inventory.import_csv, conn, text)
