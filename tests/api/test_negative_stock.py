# AC#5: below-zero movement returns 409, stock and movements unchanged
import json
import os
import urllib.error
import urllib.request
import uuid


def _call(method, path, body=None):
    base_url = os.environ["TFACTORY_TARGET_URL"]
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{base_url}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        return exc.code, json.loads(raw) if raw else None


def _new_part_with_stock(stock):
    sku = "N" + uuid.uuid4().hex[:10].upper()
    status, _ = _call("POST", "/api/parts", {"sku": sku, "name": "Widget"})
    assert status == 201
    status, _ = _call(
        "POST", f"/api/parts/{sku}/movements", {"change": stock, "reason": "initial"}
    )
    assert status == 201
    return sku


def test_movement_below_zero_returns_409():
    sku = _new_part_with_stock(5)
    status, body = _call(
        "POST", f"/api/parts/{sku}/movements", {"change": -6, "reason": "too much"}
    )
    assert status == 409
    assert "detail" in body


def test_movement_below_zero_leaves_on_hand_unchanged():
    sku = _new_part_with_stock(5)
    _call("POST", f"/api/parts/{sku}/movements", {"change": -6, "reason": "too much"})
    status, part = _call("GET", f"/api/parts/{sku}")
    assert status == 200
    assert part["on_hand"] == 5


def test_movement_below_zero_leaves_movement_list_unchanged():
    sku = _new_part_with_stock(5)
    _, before = _call("GET", f"/api/parts/{sku}/movements")
    status, _ = _call(
        "POST", f"/api/parts/{sku}/movements", {"change": -6, "reason": "too much"}
    )
    assert status == 409
    _, after = _call("GET", f"/api/parts/{sku}/movements")
    assert after == before
    assert len(after) == 1


def test_movement_to_exactly_zero_is_allowed():
    sku = _new_part_with_stock(5)
    status, movement = _call(
        "POST", f"/api/parts/{sku}/movements", {"change": -5, "reason": "all out"}
    )
    assert status == 201
    assert movement["balance"] == 0
