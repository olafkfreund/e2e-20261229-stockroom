# Criterion (AC#6): 25 concurrent requests, exactly 10 return 201, others 409, on_hand 0.
# A part with 10 on hand and 25 requests that each take 1 arrive at once:
# exactly 10 return 201, all others return 409, and on_hand is 0.
import json
import os
import threading
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor


def _request(method, url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        url, data=data, method=method, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode() or "null")
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = raw
        return exc.code, payload


def test_concurrent_movements_25_takes_of_1_from_stock_10_yield_10_201_15_409_on_hand_0():
    base_url = os.environ["TFACTORY_TARGET_URL"]
    sku = "C" + uuid.uuid4().hex[:10].upper()

    status, _ = _request(
        "POST", f"{base_url}/api/parts", {"sku": sku, "name": "Concurrent part"}
    )
    assert status == 201
    status, _ = _request(
        "POST",
        f"{base_url}/api/parts/{sku}/movements",
        {"change": 10, "reason": "initial stock"},
    )
    assert status == 201

    barrier = threading.Barrier(25)

    def take_one(_):
        barrier.wait(timeout=30)
        status, _body = _request(
            "POST",
            f"{base_url}/api/parts/{sku}/movements",
            {"change": -1, "reason": "concurrent take"},
        )
        return status

    with ThreadPoolExecutor(max_workers=25) as pool:
        statuses = list(pool.map(take_one, range(25)))

    assert len(statuses) == 25
    assert statuses.count(201) == 10
    assert statuses.count(409) == 15

    status, part = _request("GET", f"{base_url}/api/parts/{sku}")
    assert status == 200
    assert part["on_hand"] == 0
