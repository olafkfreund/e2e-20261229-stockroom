# Criterion (AC#3): GET /api/parts/{sku} returns one part, 404 for unknown SKU.
# Subtask: verify GET /api/parts/{sku} returns the part case-insensitively
# and 404 for an unknown SKU.
# Target: stockroom/api/parts.py::get_part

import os
import json
import uuid
import urllib.request
import urllib.error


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
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            payload = json.loads(raw) if raw else None
        except ValueError:
            payload = raw
        return exc.code, payload


def _create_part(sku):
    return _request(
        "POST",
        "/api/parts",
        {"sku": sku, "name": f"Part {sku}", "reorder_level": 0},
    )


def test_get_part_existing_sku_returns_200_with_part():
    sku = f"GP-{uuid.uuid4().hex[:8].upper()}"
    _create_part(sku)
    status, body = _request("GET", f"/api/parts/{sku}")
    assert status == 200
    assert isinstance(body, dict)
    assert str(body.get("sku", "")).lower() == sku.lower()


def test_get_part_lowercase_sku_returns_200_case_insensitive():
    sku = f"GP-{uuid.uuid4().hex[:8].upper()}"
    _create_part(sku)
    status, body = _request("GET", f"/api/parts/{sku.lower()}")
    assert status == 200
    assert str(body.get("sku", "")).lower() == sku.lower()


def test_get_part_unknown_sku_returns_404():
    sku = f"NOPE-{uuid.uuid4().hex}"
    status, _ = _request("GET", f"/api/parts/{sku}")
    assert status == 404
