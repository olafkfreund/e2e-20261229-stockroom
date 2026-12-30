"""Tests for the reorder report and the CSV import endpoint."""

from __future__ import annotations

import re
from typing import Callable

import pytest
from fastapi.testclient import TestClient


def _import(client: TestClient, text: str, content_type: str = "text/csv"):
    return client.post(
        "/api/import", content=text.encode("utf-8"), headers={"Content-Type": content_type}
    )


def _parts(client: TestClient) -> list:
    resp = client.get("/api/parts")
    assert resp.status_code == 200, resp.text
    return resp.json()


def _mentions_line(detail: str, line: int) -> bool:
    return re.search(rf"(?<!\d){line}(?!\d)", detail) is not None


# --- reorder report ---------------------------------------------------------


def test_reorder_empty_when_no_parts(client: TestClient) -> None:
    resp = client.get("/api/reorder")
    assert resp.status_code == 200
    assert resp.json() == []


def test_reorder_includes_only_parts_below_level(
    client: TestClient, make_part: Callable[..., dict]
) -> None:
    make_part("LOW", reorder_level=10, stock=3)
    make_part("EQUAL", reorder_level=5, stock=5)
    make_part("ABOVE", reorder_level=2, stock=8)
    make_part("ZERO", reorder_level=0)

    resp = client.get("/api/reorder")
    assert resp.status_code == 200, resp.text
    assert resp.json() == [
        {"sku": "LOW", "name": "Part LOW", "on_hand": 3, "reorder_level": 10, "missing": 7}
    ]


def test_reorder_sorted_by_missing_desc_then_sku(
    client: TestClient, make_part: Callable[..., dict]
) -> None:
    make_part("B-2", reorder_level=5, stock=2)  # missing 3
    make_part("A-1", reorder_level=4, stock=1)  # missing 3
    make_part("C-3", reorder_level=10)  # missing 10
    make_part("D-4", reorder_level=2, stock=1)  # missing 1

    resp = client.get("/api/reorder")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [(p["sku"], p["missing"]) for p in body] == [
        ("C-3", 10),
        ("A-1", 3),
        ("B-2", 3),
        ("D-4", 1),
    ]
    for item in body:
        assert item["missing"] == item["reorder_level"] - item["on_hand"]


def test_reorder_reflects_movements(client: TestClient, make_part: Callable[..., dict]) -> None:
    make_part("GEAR", reorder_level=5, stock=5)
    assert client.get("/api/reorder").json() == []

    resp = client.post("/api/parts/GEAR/movements", json={"change": -2, "reason": "used"})
    assert resp.status_code == 201, resp.text
    body = client.get("/api/reorder").json()
    assert [(p["sku"], p["missing"]) for p in body] == [("GEAR", 2)]


# --- import: success --------------------------------------------------------


def test_import_creates_parts(client: TestClient) -> None:
    text = "sku,name,reorder_level\nbolt-1,Bolt,5\nNUT-2,Nut,0\n"
    resp = _import(client, text)
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"created": 2, "updated": 0}
    assert _parts(client) == [
        {"sku": "BOLT-1", "name": "Bolt", "on_hand": 0, "reorder_level": 5},
        {"sku": "NUT-2", "name": "Nut", "on_hand": 0, "reorder_level": 0},
    ]


def test_import_updates_existing_without_changing_on_hand(
    client: TestClient, make_part: Callable[..., dict]
) -> None:
    make_part("BOLT-1", name="Old bolt", reorder_level=1, stock=7)
    text = "sku,name,reorder_level\nbolt-1,New bolt,9\nWASHER,Washer,3\n"
    resp = _import(client, text)
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"created": 1, "updated": 1}

    part = client.get("/api/parts/BOLT-1").json()
    assert part == {"sku": "BOLT-1", "name": "New bolt", "on_hand": 7, "reorder_level": 9}
    movements = client.get("/api/parts/BOLT-1/movements").json()
    assert len(movements) == 1
    assert client.get("/api/parts/WASHER").json()["on_hand"] == 0


def test_import_header_only_is_noop(client: TestClient) -> None:
    resp = _import(client, "sku,name,reorder_level\n")
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"created": 0, "updated": 0}
    assert _parts(client) == []


def test_import_accepts_content_type_with_charset(client: TestClient) -> None:
    resp = _import(client, "sku,name,reorder_level\nA,Alpha,1\n", "text/csv; charset=utf-8")
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"created": 1, "updated": 0}


def test_import_handles_quoted_name_with_comma(client: TestClient) -> None:
    resp = _import(client, 'sku,name,reorder_level\nA,"Bolt, M8",1\n')
    assert resp.status_code == 200, resp.text
    assert client.get("/api/parts/A").json()["name"] == "Bolt, M8"


# --- import: validation -----------------------------------------------------


@pytest.mark.parametrize(
    "bad_row",
    [
        pytest.param("BAD SKU,Name,1", id="sku-with-space"),
        pytest.param("TOO-LONG-SKU-123456789,Name,1", id="sku-too-long"),
        pytest.param(",Name,1", id="empty-sku"),
        pytest.param("GOOD-3,,1", id="empty-name"),
        pytest.param("GOOD-3,   ,1", id="blank-name"),
        pytest.param("GOOD-3,Name,-1", id="negative-level"),
        pytest.param("GOOD-3,Name,1.5", id="decimal-level"),
        pytest.param("GOOD-3,Name,abc", id="non-integer-level"),
        pytest.param("GOOD-3,Name,", id="empty-level"),
        pytest.param("GOOD-3,Name", id="too-few-columns"),
        pytest.param("GOOD-3,Name,1,extra", id="too-many-columns"),
        pytest.param("good-1,Again,2", id="duplicate-sku"),
    ],
)
def test_import_invalid_row_rejects_whole_file(
    client: TestClient, make_part: Callable[..., dict], bad_row: str
) -> None:
    make_part("EXISTING", name="Existing", reorder_level=4, stock=2)
    before = _parts(client)
    text = (
        "sku,name,reorder_level\n"
        "GOOD-1,Good one,1\n"
        "EXISTING,Renamed,8\n"
        f"{bad_row}\n"
        "GOOD-2,Good two,2\n"
    )
    resp = _import(client, text)
    assert resp.status_code == 422, resp.text
    detail = resp.json()["detail"]
    assert isinstance(detail, str)
    assert _mentions_line(detail, 4), detail
    assert _parts(client) == before


def test_import_reports_first_bad_line(client: TestClient) -> None:
    text = "sku,name,reorder_level\nA,Alpha,1\nB,Beta,x\nC,,1\n"
    resp = _import(client, text)
    assert resp.status_code == 422, resp.text
    detail = resp.json()["detail"]
    assert _mentions_line(detail, 3), detail
    assert not _mentions_line(detail, 4), detail
    assert _parts(client) == []


@pytest.mark.parametrize(
    "header",
    [
        pytest.param("sku,name", id="missing-column"),
        pytest.param("name,sku,reorder_level", id="wrong-order"),
        pytest.param("sku,name,level", id="wrong-name"),
        pytest.param("A,Alpha,1", id="no-header"),
    ],
)
def test_import_bad_header_returns_422_line_1(client: TestClient, header: str) -> None:
    resp = _import(client, f"{header}\nB,Beta,2\n")
    assert resp.status_code == 422, resp.text
    detail = resp.json()["detail"]
    assert _mentions_line(detail, 1), detail
    assert _parts(client) == []


def test_import_empty_body_returns_422(client: TestClient) -> None:
    resp = _import(client, "")
    assert resp.status_code == 422, resp.text
    assert _mentions_line(resp.json()["detail"], 1)


@pytest.mark.parametrize(
    "content_type",
    ["application/json", "text/plain", "application/x-www-form-urlencoded"],
)
def test_import_wrong_content_type_returns_415(client: TestClient, content_type: str) -> None:
    resp = _import(client, "sku,name,reorder_level\nA,Alpha,1\n", content_type)
    assert resp.status_code == 415, resp.text
    detail = resp.json()["detail"]
    assert isinstance(detail, str) and detail
    assert _parts(client) == []


def test_import_missing_content_type_returns_415(client: TestClient) -> None:
    resp = client.post("/api/import", content=b"sku,name,reorder_level\nA,Alpha,1\n")
    assert resp.status_code == 415, resp.text
    assert resp.json()["detail"]
    assert _parts(client) == []
