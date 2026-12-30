"""Tests for persistence across restarts and the command-line interface."""

from __future__ import annotations

import socket
from pathlib import Path
from typing import Optional

import httpx
import pytest

from stockroom.__main__ import parse_args
from tests.conftest import LiveServer

REQUEST_TIMEOUT = 10.0


def _get(server: LiveServer, path: str, **kwargs) -> httpx.Response:
    return httpx.get(f"{server.base_url}{path}", timeout=REQUEST_TIMEOUT, **kwargs)


def _post(server: LiveServer, path: str, **kwargs) -> httpx.Response:
    return httpx.post(f"{server.base_url}{path}", timeout=REQUEST_TIMEOUT, **kwargs)


def _non_loopback_ipv4() -> Optional[str]:
    """Discover a local non-loopback IPv4 address, or ``None`` if there is none.

    Connecting a UDP socket sends no packets; it only makes the kernel pick the
    outgoing interface, whose address ``getsockname`` then reports.
    """
    for target in ("10.255.255.255", "192.0.2.1", "8.8.8.8"):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect((target, 1))
                address = sock.getsockname()[0]
        except OSError:
            continue
        if address and not address.startswith("127.") and address != "0.0.0.0":
            return address
    return None


def test_data_and_idempotency_keys_survive_restart(live_server: LiveServer) -> None:
    for sku, name, level in (("PERS-1", "Bolt", 5), ("PERS-2", "Nut", 0)):
        resp = _post(live_server, "/api/parts", json={"sku": sku, "name": name, "reorder_level": level})
        assert resp.status_code == 201, resp.text

    resp = _post(live_server, "/api/parts/PERS-1/movements", json={"change": 10, "reason": "delivery"})
    assert resp.status_code == 201, resp.text
    resp = _post(live_server, "/api/parts/PERS-1/movements", json={"change": -3, "reason": "used"})
    assert resp.status_code == 201, resp.text

    keyed_body = {"change": 4, "reason": "keyed delivery"}
    headers = {"Idempotency-Key": "restart-key"}
    keyed = _post(live_server, "/api/parts/PERS-2/movements", json=keyed_body, headers=headers)
    assert keyed.status_code == 201, keyed.text

    parts_before = _get(live_server, "/api/parts").json()
    history_1_before = _get(live_server, "/api/parts/PERS-1/movements").json()
    history_2_before = _get(live_server, "/api/parts/PERS-2/movements").json()

    live_server.restart()

    parts_after = _get(live_server, "/api/parts")
    assert parts_after.status_code == 200, parts_after.text
    assert parts_after.json() == parts_before
    by_sku = {part["sku"]: part for part in parts_after.json()}
    assert by_sku["PERS-1"]["on_hand"] == 7
    assert by_sku["PERS-1"]["reorder_level"] == 5
    assert by_sku["PERS-2"]["on_hand"] == 4

    assert _get(live_server, "/api/parts/PERS-1/movements").json() == history_1_before
    assert _get(live_server, "/api/parts/PERS-2/movements").json() == history_2_before
    assert [m["change"] for m in history_1_before] == [-3, 10]

    replay = _post(live_server, "/api/parts/PERS-2/movements", json=keyed_body, headers=headers)
    assert replay.status_code == 200, replay.text
    assert replay.json() == keyed.json()
    assert _get(live_server, "/api/parts/PERS-2").json()["on_hand"] == 4
    assert len(_get(live_server, "/api/parts/PERS-2/movements").json()) == 1


def test_parse_args_defaults() -> None:
    args = parse_args([])
    assert args.host == "127.0.0.1"
    assert args.port == 8000
    assert args.db == "stockroom.db"


def test_parse_args_overrides() -> None:
    args = parse_args(["--host", "0.0.0.0", "--port", "9123", "--db", "other.db"])
    assert args.host == "0.0.0.0"
    assert args.port == 9123
    assert args.db == "other.db"


def test_default_bind_is_loopback(live_server: LiveServer) -> None:
    assert _get(live_server, "/health").status_code == 200

    address = _non_loopback_ipv4()
    if address is None:
        pytest.skip("no non-loopback IPv4 address available on this host")
    with pytest.raises(OSError):
        with socket.create_connection((address, live_server.port), timeout=2.0):
            pass


def test_missing_db_file_is_created_on_start(tmp_path: Path) -> None:
    db_file = tmp_path / "nested-missing.db"
    assert not db_file.exists()
    server = LiveServer(str(db_file))
    server.start()
    try:
        assert db_file.exists()
        assert _get(server, "/api/parts").json() == []
    finally:
        server.stop()
