# AC#8: GET /api/parts/{sku}/movements returns the movements of the part, newest
# first. The optional `limit` (1 to 100, default 50) keeps the newest ones. The
# changes of all movements of a part always add up to its `on_hand`.
import json
import os
import urllib.error
import urllib.request
import uuid

import pytest


def _call(method, path, body=None):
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
    value = "M" + uuid.uuid4().hex[:12].upper()
    status, _ = _call("POST", "/api/parts", {"sku": value, "name": "Widget"})
    assert status == 201
    return value


def _move(sku, change, reason="test"):
    status, body = _call(
        "POST", f"/api/parts/{sku}/movements", {"change": change, "reason": reason}
    )
    assert status == 201
    return body


def test_list_movements_returns_newest_first(sku):
    first = _move(sku, 5)
    second = _move(sku, 3)
    third = _move(sku, -2)

    status, body = _call("GET", f"/api/parts/{sku}/movements")

    assert status == 200
    assert [m["id"] for m in body] == [third["id"], second["id"], first["id"]]
    assert [m["change"] for m in body] == [-2, 3, 5]


def test_list_movements_limit_keeps_newest(sku):
    _move(sku, 1)
    _move(sku, 2)
    third = _move(sku, 3)
    fourth = _move(sku, 4)

    status, body = _call("GET", f"/api/parts/{sku}/movements?limit=2")

    assert status == 200
    assert [m["id"] for m in body] == [fourth["id"], third["id"]]


def test_list_movements_limit_1_returns_single_newest(sku):
    _move(sku, 1)
    last = _move(sku, 2)

    status, body = _call("GET", f"/api/parts/{sku}/movements?limit=1")

    assert status == 200
    assert [m["id"] for m in body] == [last["id"]]


def test_list_movements_default_limit_is_50(sku):
    for _ in range(52):
        _move(sku, 1)

    status, body = _call("GET", f"/api/parts/{sku}/movements")

    assert status == 200
    assert len(body) == 50


def test_list_movements_limit_100_allowed(sku):
    _move(sku, 1)

    status, body = _call("GET", f"/api/parts/{sku}/movements?limit=100")

    assert status == 200
    assert len(body) == 1


@pytest.mark.parametrize("limit", ["0", "101", "-1", "abc"])
def test_list_movements_limit_out_of_range_returns_422(sku, limit):
    status, body = _call("GET", f"/api/parts/{sku}/movements?limit={limit}")

    assert status == 422
    assert "detail" in body


def test_list_movements_changes_sum_to_on_hand(sku):
    for change in (10, -3, 7, -4, 1):
        _move(sku, change)

    _, movements = _call("GET", f"/api/parts/{sku}/movements")
    _, part = _call("GET", f"/api/parts/{sku}")

    assert sum(m["change"] for m in movements) == part["on_hand"]
    assert part["on_hand"] == 11
