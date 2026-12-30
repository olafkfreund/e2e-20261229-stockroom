# Criterion (AC#3): GET /api/parts returns all parts sorted by SKU
import os
import uuid

import pytest

try:
    import httpx
except ImportError:  # pragma: no cover
    httpx = None
import json
import urllib.error
import urllib.request


def _base():
    return os.environ["TFACTORY_TARGET_URL"]


def _request(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        _base() + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw) if raw else None
        except ValueError:
            return e.code, None


@pytest.fixture
def created_skus():
    skus = []
    yield skus
    for sku in skus:
        try:
            _request("DELETE", f"/api/parts/{sku}")
        except Exception:
            pass


def test_list_parts_returns_all_created_parts_sorted_by_sku(created_skus):
    suffix = uuid.uuid4().hex[:8].upper()
    skus = [f"ZZ-{suffix}-C", f"ZZ-{suffix}-A", f"ZZ-{suffix}-B"]
    for sku in skus:
        status, _ = _request(
            "POST", "/api/parts", {"sku": sku, "name": f"Part {sku}"}
        )
        assert status in (200, 201)
        created_skus.append(sku)

    status, body = _request("GET", "/api/parts")

    assert status == 200
    assert isinstance(body, list)
    listed = [p["sku"] for p in body]
    mine = [s for s in listed if s in skus]
    assert mine == sorted(skus)
    assert listed == sorted(listed)
