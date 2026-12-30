"""Pydantic v2 request/response models and SKU rules."""

from __future__ import annotations

import re
from typing import Optional

from pydantic import BaseModel, Field, StrictInt, StrictStr, field_validator

# 1 to 20 characters: ASCII letters, digits and "-".
SKU_PATTERN = r"^[A-Za-z0-9-]{1,20}$"
_SKU_RE = re.compile(SKU_PATTERN)


def normalize_sku(s: object) -> Optional[str]:
    """Return the upper-cased SKU, or None if it breaks the SKU rule."""
    if not isinstance(s, str) or not _SKU_RE.fullmatch(s):
        return None
    return s.upper()


def _non_empty_stripped(value: str, field: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError(f"{field} must not be empty")
    return value


class PartCreate(BaseModel):
    sku: StrictStr
    name: StrictStr
    reorder_level: StrictInt = Field(default=0, ge=0)

    @field_validator("sku")
    @classmethod
    def _check_sku(cls, v: str) -> str:
        sku = normalize_sku(v)
        if sku is None:
            raise ValueError("sku must be 1 to 20 characters: letters, digits and '-'")
        return sku

    @field_validator("name")
    @classmethod
    def _check_name(cls, v: str) -> str:
        return _non_empty_stripped(v, "name")


class Part(BaseModel):
    sku: str
    name: str
    on_hand: int
    reorder_level: int


class MovementCreate(BaseModel):
    change: StrictInt
    reason: StrictStr

    @field_validator("change")
    @classmethod
    def _check_change(cls, v: int) -> int:
        if v == 0:
            raise ValueError("change must not be 0")
        return v

    @field_validator("reason")
    @classmethod
    def _check_reason(cls, v: str) -> str:
        return _non_empty_stripped(v, "reason")


class Movement(BaseModel):
    id: int
    sku: str
    change: int
    reason: str
    balance: int
    at: str


class ReorderItem(Part):
    missing: int


class ImportResult(BaseModel):
    created: int
    updated: int
