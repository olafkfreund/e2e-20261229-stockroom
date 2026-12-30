"""Tests for recording and listing stock movements."""

from __future__ import annotations

import re
from typing import Callable

import pytest
from fastapi.testclient import TestClient

AT_RE = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")


def _on_hand(client: TestClient, sku: str) -> int:
    resp = client.get(f"/api/parts/{sku}")
    assert resp.status_code == 200, resp.text
    return resp.json()["on_hand"]


def _movements(client: TestClient, sku: str, **params: object) -> list:
    resp = client.get(f"/api/parts/{sku}/movements", params=params)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _post(client: TestClient, sku: str, change: int, reason: str = "test"):
    return client.post(f"/api/parts/{sku}/movements", json={"change": change, "reason": reason})


def test_inbound_movement_returns_201_and_updates_on_hand(
    client: TestClient, make_part: Callable[..., dict]
) -> None:
    make_part("BOLT-10")

    resp = client.post(
        "/api/parts/bolt-10/movements", json={"change": 12, "reason": "delivery"}
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert set(body) == {"id", "sku", "change", "reason", "balance", "at"}
    assert isinstance(body["id"], int)
    assert body["sku"] == "BOLT-10"
    assert body["change"] == 12
    assert body["reason"] == "delivery"
    assert body["balance"] == 12
    assert AT_RE.match(body["at"]), body["at"]

    assert _on_hand(client, "BOLT-10") == 12


def test_outbound_movement_returns_201_and_updates_on_hand(
    client: TestClient, make_part: Callable[..., dict]
) -> None:
    make_part("NUT-1", stock=10)

    resp = _post(client, "nut-1", -4, "picked for order")
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert isinstance(body["id"], int)
    assert body["sku"] == "NUT-1"
    assert body["change"] == -4
    assert body["reason"] == "picked for order"
    assert body["balance"] == 6
    assert AT_RE.match(body["at"]), body["at"]

    assert _on_hand(client, "NUT-1") == 6


def test_outbound_taking_all_stock_is_allowed(
    client: TestClient, make_part: Callable[..., dict]
) -> None:
    make_part("NUT-2", stock=5)
    resp = _post(client, "NUT-2", -5)
    assert resp.status_code == 201, resp.text
    assert resp.json()["balance"] == 0
    assert _on_hand(client, "NUT-2") == 0


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"change": 0, "reason": "nothing"}, id="change-zero"),
        pytest.param({"change": 5, "reason": ""}, id="empty-reason"),
        pytest.param({"change": 5, "reason": "   "}, id="blank-reason"),
        pytest.param({"reason": "no change"}, id="missing-change"),
        pytest.param({"change": 5}, id="missing-reason"),
        pytest.param({}, id="empty-body"),
    ],
)
def test_invalid_movement_returns_422(
    client: TestClient, make_part: Callable[..., dict], payload: dict
) -> None:
    make_part("WASHER-1", stock=3)

    resp = client.post("/api/parts/WASHER-1/movements", json=payload)
    assert resp.status_code == 422, resp.text
    assert "detail" in resp.json()

    assert _on_hand(client, "WASHER-1") == 3
    assert len(_movements(client, "WASHER-1")) == 1


def test_movement_for_unknown_sku_returns_404(client: TestClient) -> None:
    resp = _post(client, "NOPE-1", 5)
    assert resp.status_code == 404, resp.text
    assert "detail" in resp.json()


def test_list_movements_for_unknown_sku_returns_404(client: TestClient) -> None:
    resp = client.get("/api/parts/NOPE-1/movements")
    assert resp.status_code == 404, resp.text
    assert "detail" in resp.json()


def test_overdraw_returns_409_and_changes_nothing(
    client: TestClient, make_part: Callable[..., dict]
) -> None:
    make_part("GEAR-7", stock=3)
    before = _movements(client, "GEAR-7")

    resp = _post(client, "GEAR-7", -4, "too many")
    assert resp.status_code == 409, resp.text
    assert "detail" in resp.json()

    assert _on_hand(client, "GEAR-7") == 3
    assert _movements(client, "GEAR-7") == before


def test_overdraw_on_empty_part_returns_409(
    client: TestClient, make_part: Callable[..., dict]
) -> None:
    make_part("GEAR-8")
    resp = _post(client, "GEAR-8", -1)
    assert resp.status_code == 409, resp.text
    assert _on_hand(client, "GEAR-8") == 0
    assert _movements(client, "GEAR-8") == []


def test_list_movements_newest_first(
    client: TestClient, make_part: Callable[..., dict]
) -> None:
    make_part("PIN-3")
    created = []
    for change in (5, 3, -2, 7):
        resp = _post(client, "PIN-3", change)
        assert resp.status_code == 201, resp.text
        created.append(resp.json())

    listed = _movements(client, "pin-3")
    assert listed == list(reversed(created))
    assert [m["change"] for m in listed] == [7, -2, 3, 5]
    assert [m["balance"] for m in listed] == [13, 6, 8, 5]


def test_list_movements_only_returns_own_part(
    client: TestClient, make_part: Callable[..., dict]
) -> None:
    make_part("A-1", stock=2)
    make_part("B-1", stock=4)
    listed = _movements(client, "A-1")
    assert len(listed) == 1
    assert all(m["sku"] == "A-1" for m in listed)


def test_limit_keeps_newest(client: TestClient, make_part: Callable[..., dict]) -> None:
    make_part("CLIP-9")
    for change in range(1, 8):
        assert _post(client, "CLIP-9", change).status_code == 201

    listed = _movements(client, "CLIP-9", limit=3)
    assert [m["change"] for m in listed] == [7, 6, 5]

    assert len(_movements(client, "CLIP-9", limit=100)) == 7


def test_default_limit_is_50(client: TestClient, make_part: Callable[..., dict]) -> None:
    make_part("SPRING-2")
    for _ in range(55):
        assert _post(client, "SPRING-2", 1).status_code == 201

    listed = _movements(client, "SPRING-2")
    assert len(listed) == 50
    assert listed[0]["balance"] == 55
    assert listed[-1]["balance"] == 6


@pytest.mark.parametrize("limit", [0, 101, -1])
def test_limit_out_of_range_returns_422(
    client: TestClient, make_part: Callable[..., dict], limit: int
) -> None:
    make_part("CLIP-1", stock=1)
    resp = client.get("/api/parts/CLIP-1/movements", params={"limit": limit})
    assert resp.status_code == 422, resp.text
    assert "detail" in resp.json()


def test_sum_of_changes_equals_on_hand(
    client: TestClient, make_part: Callable[..., dict]
) -> None:
    make_part("MIX-1")
    for change in (10, -3, 4, -11, 25, -1):
        assert _post(client, "MIX-1", change).status_code == 201
    # Rejected movements must not count.
    assert _post(client, "MIX-1", -100).status_code == 409
    assert _post(client, "MIX-1", 0).status_code == 422

    listed = _movements(client, "MIX-1", limit=100)
    on_hand = _on_hand(client, "MIX-1")
    assert on_hand == 24
    assert sum(m["change"] for m in listed) == on_hand
    assert listed[0]["balance"] == on_hand
