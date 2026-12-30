"""Part catalogue: creating, reading, reorder report and CSV import."""

from __future__ import annotations

import csv
import io
import sqlite3
from typing import List, Optional, Tuple

from .db import transaction
from .errors import ConflictError, ImportValidationError, NotFoundError
from .schemas import ImportResult, Part, PartCreate, ReorderItem, normalize_sku

CSV_HEADER = ["sku", "name", "reorder_level"]
_MAX_INT = 2**63 - 1  # largest value SQLite can store in an INTEGER column

_PART_COLUMNS = "sku, name, on_hand, reorder_level"


def _row_to_part(row: sqlite3.Row) -> Part:
    return Part(
        sku=row["sku"],
        name=row["name"],
        on_hand=row["on_hand"],
        reorder_level=row["reorder_level"],
    )


def create_part(conn: sqlite3.Connection, data: PartCreate) -> Part:
    """Insert a new part with on_hand 0. The SKU is already upper-cased by PartCreate."""
    try:
        with transaction(conn):
            conn.execute(
                "INSERT INTO parts (sku, name, on_hand, reorder_level) VALUES (?, ?, 0, ?)",
                (data.sku, data.name, data.reorder_level),
            )
    except sqlite3.IntegrityError:
        raise ConflictError(f"Part with sku {data.sku} already exists") from None
    return Part(sku=data.sku, name=data.name, on_hand=0, reorder_level=data.reorder_level)


def list_parts(conn: sqlite3.Connection) -> List[Part]:
    rows = conn.execute(f"SELECT {_PART_COLUMNS} FROM parts ORDER BY sku").fetchall()
    return [_row_to_part(r) for r in rows]


def get_part(conn: sqlite3.Connection, sku: str) -> Part:
    normalized = normalize_sku(sku)
    if normalized is None:
        raise NotFoundError(f"Part {sku} not found")
    row = conn.execute(
        f"SELECT {_PART_COLUMNS} FROM parts WHERE sku = ?", (normalized,)
    ).fetchone()
    if row is None:
        raise NotFoundError(f"Part {normalized} not found")
    return _row_to_part(row)


def reorder_list(conn: sqlite3.Connection) -> List[ReorderItem]:
    rows = conn.execute(
        f"SELECT {_PART_COLUMNS}, reorder_level - on_hand AS missing FROM parts "
        "WHERE on_hand < reorder_level ORDER BY missing DESC, sku ASC"
    ).fetchall()
    return [
        ReorderItem(
            sku=r["sku"],
            name=r["name"],
            on_hand=r["on_hand"],
            reorder_level=r["reorder_level"],
            missing=r["missing"],
        )
        for r in rows
    ]


def _is_blank(row: List[str]) -> bool:
    return not row or (len(row) == 1 and not row[0].strip())


def _parse_reorder_level(value: str) -> Optional[int]:
    value = value.strip()
    if not value or not value.isascii() or not value.isdigit():
        return None
    level = int(value)
    return level if level <= _MAX_INT else None


def _parse_csv(text: str) -> List[Tuple[str, str, int]]:
    """Validate the whole CSV text and return (sku, name, reorder_level) rows."""
    if text.startswith("﻿"):
        text = text[1:]
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    rows: List[Tuple[str, str, int]] = []
    seen: set = set()
    try:
        header = next(reader, None)
        if header is None or [c.strip() for c in header] != CSV_HEADER:
            raise ImportValidationError(
                "Line 1: header must be exactly 'sku,name,reorder_level'"
            )
        for row in reader:
            line = reader.line_num
            if _is_blank(row):
                continue
            if len(row) != 3:
                raise ImportValidationError(
                    f"Line {line}: expected 3 columns, got {len(row)}"
                )
            raw_sku, raw_name, raw_level = row
            sku = normalize_sku(raw_sku.strip())
            if sku is None:
                raise ImportValidationError(
                    f"Line {line}: invalid sku {raw_sku!r}; "
                    "it must be 1 to 20 characters: letters, digits and '-'"
                )
            name = raw_name.strip()
            if not name:
                raise ImportValidationError(f"Line {line}: name must not be empty")
            level = _parse_reorder_level(raw_level)
            if level is None:
                raise ImportValidationError(
                    f"Line {line}: invalid reorder_level {raw_level!r}; "
                    "it must be an integer of 0 or more"
                )
            if sku in seen:
                raise ImportValidationError(
                    f"Line {line}: duplicate sku {sku} earlier in the file"
                )
            seen.add(sku)
            rows.append((sku, name, level))
    except csv.Error as exc:
        raise ImportValidationError(f"Line {max(reader.line_num, 1)}: malformed CSV ({exc})") from None
    return rows


def import_csv(conn: sqlite3.Connection, text: str) -> ImportResult:
    """Validate every row first, then upsert all parts in one transaction."""
    rows = _parse_csv(text)
    created = updated = 0
    with transaction(conn):
        for sku, name, level in rows:
            exists = conn.execute("SELECT 1 FROM parts WHERE sku = ?", (sku,)).fetchone()
            if exists:
                conn.execute(
                    "UPDATE parts SET name = ?, reorder_level = ? WHERE sku = ?",
                    (name, level, sku),
                )
                updated += 1
            else:
                conn.execute(
                    "INSERT INTO parts (sku, name, on_hand, reorder_level) VALUES (?, ?, 0, ?)",
                    (sku, name, level),
                )
                created += 1
    return ImportResult(created=created, updated=updated)
