# Criterion (AC#2): POST /api/parts returns 201, 409 on duplicate SKU, and 422 on invalid input.
# Created part has on_hand 0 and default reorder_level 0; duplicate SKU check is case-insensitive;
# bad SKU, empty name or negative reorder_level return 422.
import json
import os
import urllib.error
import urllib.request
import uuid

import pytest


def _post(payload):
    base_url = os.environ["TFACTORY_TARGET_URL"]
    req = urllib.request.Request(
        f"{base_url}/api/parts",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as e:
        body = e.read()
        try:
            return e.code, json.loads(body)
        except ValueError:
            return e.code, None


def _sku():
    return "T" + uuid.uuid4().hex[:10].upper()


def test_create_part_valid_returns_201_with_on_hand_zero_and_default_reorder_level():
    sku = _sku()
    status, body = _post({"sku": sku, "name": "Widget " + sku})
    assert status == 201
    assert body["on_hand"] == 0
    assert body["reorder_level"] == 0


def test_create_part_explicit_reorder_level_returns_201():
    sku = _sku()
    status, body = _post({"sku": sku, "name": "Widget " + sku, "reorder_level": 5})
    assert status == 201
    assert body["reorder_level"] == 5


def test_create_part_duplicate_sku_case_insensitive_returns_409():
    sku = _sku()
    first_status, _ = _post({"sku": sku, "name": "First " + sku})
    assert first_status == 201
    status, _ = _post({"sku": sku.lower(), "name": "Second " + sku})
    assert status == 409


@pytest.mark.parametrize(
    "payload",
    [
        {"sku": "bad sku!", "name": "Bad SKU"},
        {"sku": "", "name": "Empty SKU"},
        {"sku": "OKSKU1", "name": ""},
        {"sku": "OKSKU2", "name": "Neg", "reorder_level": -1},
    ],
    ids=["bad_sku", "empty_sku", "empty_name", "negative_reorder_level"],
)
def test_create_part_invalid_input_returns_422(payload):
    payload = dict(payload)
    if payload["sku"].startswith("OKSKU"):
        payload["sku"] = _sku()
    status, _ = _post(payload)
    assert status == 422
