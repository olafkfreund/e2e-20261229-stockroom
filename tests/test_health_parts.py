"""Tests for /health and the part catalogue endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


def test_health_returns_ok(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_create_part_returns_201_with_zero_stock(client: TestClient) -> None:
    resp = client.post(
        "/api/parts", json={"sku": "BOLT-10", "name": "Bolt 10mm", "reorder_level": 5}
    )
    assert resp.status_code == 201, resp.text
    assert resp.json() == {"sku": "BOLT-10", "name": "Bolt 10mm", "on_hand": 0, "reorder_level": 5}


def test_create_part_defaults_reorder_level_to_zero(client: TestClient) -> None:
    resp = client.post("/api/parts", json={"sku": "NUT-1", "name": "Nut"})
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["reorder_level"] == 0
    assert body["on_hand"] == 0


def test_create_part_upper_cases_sku(client: TestClient) -> None:
    resp = client.post("/api/parts", json={"sku": "washer-a2", "name": "Washer"})
    assert resp.status_code == 201, resp.text
    assert resp.json()["sku"] == "WASHER-A2"

    resp = client.get("/api/parts/WASHER-A2")
    assert resp.status_code == 200
    assert resp.json()["sku"] == "WASHER-A2"


def test_duplicate_sku_in_other_case_returns_409(client: TestClient) -> None:
    assert client.post("/api/parts", json={"sku": "ABC-1", "name": "First"}).status_code == 201

    resp = client.post("/api/parts", json={"sku": "abc-1", "name": "Second"})
    assert resp.status_code == 409
    assert "detail" in resp.json()

    # The original part is untouched.
    part = client.get("/api/parts/ABC-1").json()
    assert part["name"] == "First"
    assert len(client.get("/api/parts").json()) == 1


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"sku": "", "name": "Empty sku"}, id="empty-sku"),
        pytest.param({"sku": "A" * 21, "name": "Too long"}, id="sku-21-chars"),
        pytest.param({"sku": "A_B", "name": "Underscore"}, id="sku-underscore"),
        pytest.param({"sku": "A B", "name": "Space"}, id="sku-space"),
        pytest.param({"sku": "OK-1"}, id="missing-name"),
        pytest.param({"sku": "OK-1", "name": ""}, id="empty-name"),
        pytest.param({"sku": "OK-1", "name": "Neg", "reorder_level": -1}, id="negative-reorder"),
    ],
)
def test_create_part_invalid_returns_422(client: TestClient, payload: dict) -> None:
    resp = client.post("/api/parts", json=payload)
    assert resp.status_code == 422, resp.text
    assert "detail" in resp.json()
    assert client.get("/api/parts").json() == []


def test_sku_of_exactly_20_chars_is_accepted(client: TestClient) -> None:
    resp = client.post("/api/parts", json={"sku": "a" * 20, "name": "Max length"})
    assert resp.status_code == 201, resp.text
    assert resp.json()["sku"] == "A" * 20


def test_list_parts_empty(client: TestClient) -> None:
    resp = client.get("/api/parts")
    assert resp.status_code == 200
    assert resp.json() == []


def test_list_parts_sorted_by_sku(client: TestClient, make_part) -> None:
    for sku in ["zeta", "ALPHA", "m-9", "beta"]:
        make_part(sku)

    resp = client.get("/api/parts")
    assert resp.status_code == 200
    skus = [p["sku"] for p in resp.json()]
    assert skus == ["ALPHA", "BETA", "M-9", "ZETA"]


def test_get_part_by_lower_case_path(client: TestClient, make_part) -> None:
    make_part("GEAR-7", name="Gear", reorder_level=3)

    resp = client.get("/api/parts/gear-7")
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"sku": "GEAR-7", "name": "Gear", "on_hand": 0, "reorder_level": 3}


def test_get_unknown_part_returns_404(client: TestClient) -> None:
    resp = client.get("/api/parts/NOPE")
    assert resp.status_code == 404
    assert "detail" in resp.json()


def test_get_part_with_invalid_sku_path_returns_404(client: TestClient) -> None:
    resp = client.get("/api/parts/A_B")
    assert resp.status_code == 404
    assert "detail" in resp.json()


def test_every_error_body_has_detail(client: TestClient) -> None:
    client.post("/api/parts", json={"sku": "DUP", "name": "Dup"})
    responses = [
        client.post("/api/parts", json={"sku": "dup", "name": "Dup again"}),  # 409
        client.post("/api/parts", json={"sku": "", "name": "x"}),  # 422
        client.post("/api/parts", content=b"not json", headers={"content-type": "application/json"}),
        client.get("/api/parts/UNKNOWN"),  # 404
    ]
    for resp in responses:
        assert resp.status_code >= 400
        assert resp.headers["content-type"].startswith("application/json")
        assert "detail" in resp.json()
