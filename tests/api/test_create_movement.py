# AC#4: POST /api/parts/{sku}/movements with `change` and `reason` returns 201
# with the movement and changes on_hand. A `change` of 0 or an empty reason
# returns 422. An unknown SKU returns 404.
import json
import os
import urllib.error
import urllib.request
import uuid

import pytest


def _request(method, path, body=None):
    base_url = os.environ["TFACTORY_TARGET_URL"]
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(
        f"{base_url}{path}", data=data, headers=headers, method=method
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            return exc.code, json.loads(raw)
        except ValueError:
            return exc.code, raw


@pytest.fixture
def sku():
    value = "T" + uuid.uuid4().hex[:12].upper()
    status, _ = _request("POST", "/api/parts", {"sku": value, "name": "Widget"})
    assert status == 201
    return value


def test_create_movement_valid_returns_201_with_movement(sku):
    status, body = _request(
        "POST", f"/api/parts/{sku}/movements", {"change": 5, "reason": "delivery"}
    )
    assert status == 201
    assert body["sku"] == sku
    assert body["change"] == 5
    assert body["reason"] == "delivery"
    assert body["balance"] == 5


def test_create_movement_valid_updates_on_hand(sku):
    _request("POST", f"/api/parts/{sku}/movements", {"change": 7, "reason": "in"})
    status, body = _request("GET", f"/api/parts/{sku}")
    assert status == 200
    assert body["on_hand"] == 7


def test_create_movement_negative_change_reduces_on_hand(sku):
    _request("POST", f"/api/parts/{sku}/movements", {"change": 7, "reason": "in"})
    status, _ = _request(
        "POST", f"/api/parts/{sku}/movements", {"change": -3, "reason": "out"}
    )
    assert status == 201
    _, part = _request("GET", f"/api/parts/{sku}")
    assert part["on_hand"] == 4


def test_create_movement_change_zero_returns_422(sku):
    status, body = _request(
        "POST", f"/api/parts/{sku}/movements", {"change": 0, "reason": "nothing"}
    )
    assert status == 422
    assert "detail" in body


def test_create_movement_empty_reason_returns_422(sku):
    status, body = _request(
        "POST", f"/api/parts/{sku}/movements", {"change": 1, "reason": ""}
    )
    assert status == 422
    assert "detail" in body


def test_create_movement_unknown_sku_returns_404():
    unknown = "U" + uuid.uuid4().hex[:12].upper()
    status, body = _request(
        "POST", f"/api/parts/{unknown}/movements", {"change": 1, "reason": "in"}
    )
    assert status == 404
    assert "detail" in body
