# AC#7: Idempotency-Key replay 200, different body 409
# A movement request may carry the header `Idempotency-Key`. When the same key
# and the same body are sent again for the same part, the response is 200 with
# the first movement, and the stock changes only once. The same key with
# another body returns 409.
import json
import os
import urllib.error
import urllib.request
import uuid


def _request(method, path, body=None, headers=None):
    base_url = os.environ["TFACTORY_TARGET_URL"]
    hdrs = {"Content-Type": "application/json"}
    hdrs.update(headers or {})
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{base_url}{path}", data=data, headers=hdrs, method=method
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


def _new_part():
    sku = "ID-" + uuid.uuid4().hex[:10].upper()
    status, _ = _request("POST", "/api/parts", {"sku": sku, "name": "Idem part"})
    assert status == 201
    return sku


def test_idempotency_same_key_same_body_replays_200_with_first_movement():
    sku = _new_part()
    key = uuid.uuid4().hex
    body = {"change": 5, "reason": "restock"}
    headers = {"Idempotency-Key": key}

    s1, first = _request("POST", f"/api/parts/{sku}/movements", body, headers)
    s2, second = _request("POST", f"/api/parts/{sku}/movements", body, headers)

    assert s1 == 201
    assert s2 == 200
    assert second == first


def test_idempotency_replay_changes_stock_only_once():
    sku = _new_part()
    key = uuid.uuid4().hex
    body = {"change": 5, "reason": "restock"}
    headers = {"Idempotency-Key": key}

    _request("POST", f"/api/parts/{sku}/movements", body, headers)
    _request("POST", f"/api/parts/{sku}/movements", body, headers)

    status, part = _request("GET", f"/api/parts/{sku}")
    assert status == 200
    assert part["on_hand"] == 5
    status, movements = _request("GET", f"/api/parts/{sku}/movements")
    assert status == 200
    assert len(movements) == 1


def test_idempotency_same_key_other_body_returns_409():
    sku = _new_part()
    key = uuid.uuid4().hex
    headers = {"Idempotency-Key": key}

    s1, _ = _request(
        "POST", f"/api/parts/{sku}/movements",
        {"change": 5, "reason": "restock"}, headers,
    )
    s2, err = _request(
        "POST", f"/api/parts/{sku}/movements",
        {"change": 7, "reason": "restock"}, headers,
    )

    assert s1 == 201
    assert s2 == 409
    assert "detail" in err
    _, part = _request("GET", f"/api/parts/{sku}")
    assert part["on_hand"] == 5
