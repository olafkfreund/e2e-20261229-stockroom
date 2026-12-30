# Criterion (AC#9): GET /api/reorder returns the parts whose on_hand is below
# their reorder_level, each with the extra field `missing` (reorder_level minus
# on_hand), sorted by `missing` from high to low and then by SKU.
import json
import os
import urllib.error
import urllib.request
import uuid

import pytest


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
            return resp.status, json.loads(resp.read().decode() or "null")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode() or "null")


def _create_part(sku, reorder_level, on_hand=0):
    status, _ = _call(
        "POST",
        "/api/parts",
        {"sku": sku, "name": f"part {sku}", "reorder_level": reorder_level},
    )
    assert status == 201
    if on_hand:
        status, _ = _call(
            "POST",
            f"/api/parts/{sku}/movements",
            {"change": on_hand, "reason": "initial stock"},
        )
        assert status == 201


@pytest.fixture
def parts():
    prefix = uuid.uuid4().hex[:8].upper()
    skus = {name: f"{prefix}-{name}" for name in "ABCDEF"}
    _create_part(skus["C"], 10, 0)  # missing 10
    _create_part(skus["D"], 10, 3)  # missing 7
    _create_part(skus["B"], 5, 0)  # missing 5 (tie)
    _create_part(skus["A"], 5, 0)  # missing 5 (tie)
    _create_part(skus["E"], 4, 4)  # on_hand equals level: excluded
    _create_part(skus["F"], 4, 6)  # on_hand above level: excluded
    return prefix, skus


def _mine(items, prefix):
    return [i for i in items if i["sku"].startswith(prefix + "-")]


def test_reorder_list_returns_200_and_list(parts):
    status, body = _call("GET", "/api/reorder")
    assert status == 200
    assert isinstance(body, list)


def test_reorder_list_only_includes_parts_below_reorder_level(parts):
    prefix, skus = parts
    _, body = _call("GET", "/api/reorder")
    got = {i["sku"] for i in _mine(body, prefix)}
    assert got == {skus["A"], skus["B"], skus["C"], skus["D"]}


def test_reorder_list_missing_is_reorder_level_minus_on_hand(parts):
    prefix, skus = parts
    _, body = _call("GET", "/api/reorder")
    by_sku = {i["sku"]: i for i in _mine(body, prefix)}
    assert by_sku[skus["C"]]["missing"] == 10
    assert by_sku[skus["D"]]["missing"] == 7
    assert by_sku[skus["A"]]["missing"] == 5
    assert by_sku[skus["B"]]["missing"] == 5
    assert by_sku[skus["D"]]["on_hand"] == 3
    assert by_sku[skus["D"]]["reorder_level"] == 10


def test_reorder_list_sorted_by_missing_desc_then_sku(parts):
    prefix, skus = parts
    _, body = _call("GET", "/api/reorder")
    order = [i["sku"] for i in _mine(body, prefix)]
    assert order == [skus["C"], skus["D"], skus["A"], skus["B"]]
