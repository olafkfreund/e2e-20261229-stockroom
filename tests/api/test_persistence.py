# AC#11: Parts, movements and used idempotency keys are still there after the
# service is stopped and started again with the same database file.
# (Target: stockroom/app.py::create_app, exercised by launching the service
# itself twice on the same database file and talking to it over HTTP.)
import json
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

import pytest


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _call(base, method, path, body=None, headers=None):
    data = None
    hdrs = dict(headers or {})
    if body is not None:
        data = json.dumps(body).encode()
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(base + path, data=data, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode() or "null")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "null")


class _Service:
    def __init__(self, db_path):
        self.db_path = str(db_path)
        self.proc = None
        self.base = None

    def start(self):
        port = _free_port()
        self.base = f"http://127.0.0.1:{port}"
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "stockroom", "--host", "127.0.0.1",
             "--port", str(port), "--db", self.db_path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                status, _ = _call(self.base, "GET", "/health")
                if status == 200:
                    return
            except Exception:
                pass
            time.sleep(0.2)
        self.stop()
        raise RuntimeError("service did not start")

    def stop(self):
        if self.proc is not None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
            self.proc = None


@pytest.fixture
def service(tmp_path):
    svc = _Service(tmp_path / "stockroom.db")
    svc.start()
    yield svc
    svc.stop()


def _restart(svc):
    svc.stop()
    svc.start()


def test_persistence_part_survives_restart(service):
    sku = "P-" + uuid.uuid4().hex[:8].upper()
    status, _ = _call(service.base, "POST", "/api/parts",
                      {"sku": sku, "name": "Widget", "reorder_level": 3})
    assert status == 201

    _restart(service)

    status, part = _call(service.base, "GET", f"/api/parts/{sku}")
    assert status == 200
    assert part == {"sku": sku, "name": "Widget", "on_hand": 0, "reorder_level": 3}


def test_persistence_movements_and_stock_survive_restart(service):
    sku = "M-" + uuid.uuid4().hex[:8].upper()
    _call(service.base, "POST", "/api/parts", {"sku": sku, "name": "Bolt"})
    s1, m1 = _call(service.base, "POST", f"/api/parts/{sku}/movements",
                   {"change": 10, "reason": "delivery"})
    s2, m2 = _call(service.base, "POST", f"/api/parts/{sku}/movements",
                   {"change": -4, "reason": "pick"})
    assert (s1, s2) == (201, 201)

    _restart(service)

    status, part = _call(service.base, "GET", f"/api/parts/{sku}")
    assert status == 200
    assert part["on_hand"] == 6
    status, movements = _call(service.base, "GET", f"/api/parts/{sku}/movements")
    assert status == 200
    assert [m["id"] for m in movements] == [m2["id"], m1["id"]]
    assert [m["change"] for m in movements] == [-4, 10]
    assert [m["balance"] for m in movements] == [6, 10]


def test_persistence_idempotency_key_survives_restart(service):
    sku = "I-" + uuid.uuid4().hex[:8].upper()
    key = uuid.uuid4().hex
    _call(service.base, "POST", f"/api/parts", {"sku": sku, "name": "Nut"})
    body = {"change": 5, "reason": "delivery"}
    status, first = _call(service.base, "POST", f"/api/parts/{sku}/movements",
                          body, {"Idempotency-Key": key})
    assert status == 201

    _restart(service)

    status, again = _call(service.base, "POST", f"/api/parts/{sku}/movements",
                          body, {"Idempotency-Key": key})
    assert status == 200
    assert again == first
    _, part = _call(service.base, "GET", f"/api/parts/{sku}")
    assert part["on_hand"] == 5
    _, movements = _call(service.base, "GET", f"/api/parts/{sku}/movements")
    assert len(movements) == 1


def test_persistence_idempotency_key_with_other_body_conflicts_after_restart(service):
    sku = "C-" + uuid.uuid4().hex[:8].upper()
    key = uuid.uuid4().hex
    _call(service.base, "POST", "/api/parts", {"sku": sku, "name": "Nut"})
    status, _ = _call(service.base, "POST", f"/api/parts/{sku}/movements",
                      {"change": 5, "reason": "delivery"},
                      {"Idempotency-Key": key})
    assert status == 201

    _restart(service)

    status, body = _call(service.base, "POST", f"/api/parts/{sku}/movements",
                         {"change": 7, "reason": "delivery"},
                         {"Idempotency-Key": key})
    assert status == 409
    assert "detail" in body
