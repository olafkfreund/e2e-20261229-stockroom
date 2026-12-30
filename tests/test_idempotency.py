"""Tests for Idempotency-Key handling on stock movements."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, List, Tuple

import httpx
from fastapi.testclient import TestClient

from tests.conftest import LiveServer

WORKERS = 20
BARRIER_TIMEOUT = 30.0
REQUEST_TIMEOUT = 30.0


def _on_hand(client: TestClient, sku: str) -> int:
    resp = client.get(f"/api/parts/{sku}")
    assert resp.status_code == 200, resp.text
    return resp.json()["on_hand"]


def _movements(client: TestClient, sku: str) -> list:
    resp = client.get(f"/api/parts/{sku}/movements", params={"limit": 100})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _post(client: TestClient, sku: str, body: dict, key: str):
    return client.post(
        f"/api/parts/{sku}/movements", json=body, headers={"Idempotency-Key": key}
    )


def test_replay_with_same_key_and_body_returns_200_and_first_movement(
    client: TestClient, make_part: Callable[..., dict]
) -> None:
    make_part("IDEM-1")
    body = {"change": 5, "reason": "delivery"}

    first = _post(client, "IDEM-1", body, "key-abc")
    assert first.status_code == 201, first.text
    second = _post(client, "IDEM-1", body, "key-abc")
    assert second.status_code == 200, second.text

    assert second.json() == first.json()
    assert _on_hand(client, "IDEM-1") == 5
    history = _movements(client, "IDEM-1")
    assert len(history) == 1
    assert history[0] == first.json()


def test_replay_matches_sku_case_insensitively(
    client: TestClient, make_part: Callable[..., dict]
) -> None:
    make_part("IDEM-CASE")
    body = {"change": 2, "reason": "delivery"}

    first = _post(client, "IDEM-CASE", body, "k1")
    assert first.status_code == 201, first.text
    second = _post(client, "idem-case", body, "k1")
    assert second.status_code == 200, second.text
    assert second.json() == first.json()
    assert _on_hand(client, "IDEM-CASE") == 2


def test_same_key_with_different_body_returns_409_and_changes_nothing(
    client: TestClient, make_part: Callable[..., dict]
) -> None:
    make_part("IDEM-2", stock=10)

    first = _post(client, "IDEM-2", {"change": -3, "reason": "pick"}, "order-7")
    assert first.status_code == 201, first.text
    before_history = _movements(client, "IDEM-2")

    for other in (
        {"change": -4, "reason": "pick"},
        {"change": -3, "reason": "other reason"},
    ):
        resp = _post(client, "IDEM-2", other, "order-7")
        assert resp.status_code == 409, resp.text
        assert "detail" in resp.json()

    assert _on_hand(client, "IDEM-2") == 7
    assert _movements(client, "IDEM-2") == before_history

    # The original request can still be replayed afterwards.
    replay = _post(client, "IDEM-2", {"change": -3, "reason": "pick"}, "order-7")
    assert replay.status_code == 200, replay.text
    assert replay.json() == first.json()


def test_same_key_on_different_part_is_independent(
    client: TestClient, make_part: Callable[..., dict]
) -> None:
    make_part("IDEM-A")
    make_part("IDEM-B")

    a = _post(client, "IDEM-A", {"change": 4, "reason": "delivery"}, "shared-key")
    assert a.status_code == 201, a.text
    b_same = _post(client, "IDEM-B", {"change": 4, "reason": "delivery"}, "shared-key")
    assert b_same.status_code == 201, b_same.text
    assert b_same.json()["id"] != a.json()["id"]
    assert b_same.json()["sku"] == "IDEM-B"

    # A different body under the same key on yet another part is also fine.
    c = make_part("IDEM-C")
    c_resp = _post(client, c["sku"], {"change": 9, "reason": "other"}, "shared-key")
    assert c_resp.status_code == 201, c_resp.text

    assert _on_hand(client, "IDEM-A") == 4
    assert _on_hand(client, "IDEM-B") == 4
    assert _on_hand(client, "IDEM-C") == 9
    assert len(_movements(client, "IDEM-A")) == 1
    assert len(_movements(client, "IDEM-B")) == 1


def test_requests_without_key_are_not_deduplicated(
    client: TestClient, make_part: Callable[..., dict]
) -> None:
    make_part("IDEM-NOKEY")
    body = {"change": 1, "reason": "delivery"}
    for _ in range(2):
        resp = client.post("/api/parts/IDEM-NOKEY/movements", json=body)
        assert resp.status_code == 201, resp.text
    assert _on_hand(client, "IDEM-NOKEY") == 2


def test_replay_returns_first_movement_even_if_it_would_now_overdraw(
    client: TestClient, make_part: Callable[..., dict]
) -> None:
    make_part("IDEM-3", stock=5)
    body = {"change": -5, "reason": "pick"}

    first = _post(client, "IDEM-3", body, "drain")
    assert first.status_code == 201, first.text
    assert _on_hand(client, "IDEM-3") == 0

    # Replaying would overdraw if applied again, but it must not be re-applied.
    replay = _post(client, "IDEM-3", body, "drain")
    assert replay.status_code == 200, replay.text
    assert replay.json() == first.json()
    assert _on_hand(client, "IDEM-3") == 0
    assert len(_movements(client, "IDEM-3")) == 2  # initial stock + the one pick


def test_live_server_concurrent_duplicate_keyed_requests_create_one_movement(
    live_server: LiveServer,
) -> None:
    base = live_server.base_url
    sku = "IDEM-RACE"
    body = {"change": -1, "reason": "pick"}
    with httpx.Client(base_url=base, timeout=REQUEST_TIMEOUT) as setup:
        resp = setup.post("/api/parts", json={"sku": sku, "name": "Race part"})
        assert resp.status_code == 201, resp.text
        resp = setup.post(
            f"/api/parts/{sku}/movements", json={"change": 10, "reason": "initial stock"}
        )
        assert resp.status_code == 201, resp.text

    barrier = threading.Barrier(WORKERS)

    def _worker() -> Tuple[int, dict]:
        with httpx.Client(base_url=base, timeout=REQUEST_TIMEOUT) as worker_client:
            barrier.wait(timeout=BARRIER_TIMEOUT)
            resp = worker_client.post(
                f"/api/parts/{sku}/movements",
                json=body,
                headers={"Idempotency-Key": "race-key"},
            )
            return resp.status_code, resp.json()

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = [pool.submit(_worker) for _ in range(WORKERS)]
        results: List[Tuple[int, dict]] = [f.result() for f in futures]

    statuses = [status for status, _ in results]
    assert statuses.count(201) == 1, statuses
    assert statuses.count(200) == WORKERS - 1, statuses
    bodies = [payload for _, payload in results]
    assert all(b == bodies[0] for b in bodies), bodies

    with httpx.Client(base_url=base, timeout=REQUEST_TIMEOUT) as check:
        part = check.get(f"/api/parts/{sku}")
        assert part.status_code == 200, part.text
        assert part.json()["on_hand"] == 9
        history = check.get(f"/api/parts/{sku}/movements", params={"limit": 100})
        assert history.status_code == 200, history.text
    assert len(history.json()) == 2
    assert history.json()[0] == bodies[0]


def test_used_keys_survive_restart(live_server: LiveServer) -> None:
    base = live_server.base_url
    sku = "IDEM-PERSIST"
    body = {"change": 3, "reason": "delivery"}
    headers = {"Idempotency-Key": "persist-key"}
    with httpx.Client(base_url=base, timeout=REQUEST_TIMEOUT) as c:
        assert c.post("/api/parts", json={"sku": sku, "name": "P"}).status_code == 201
        first = c.post(f"/api/parts/{sku}/movements", json=body, headers=headers)
        assert first.status_code == 201, first.text

    live_server.restart()

    with httpx.Client(base_url=base, timeout=REQUEST_TIMEOUT) as c:
        replay = c.post(f"/api/parts/{sku}/movements", json=body, headers=headers)
        assert replay.status_code == 200, replay.text
        assert replay.json() == first.json()
        assert c.get(f"/api/parts/{sku}").json()["on_hand"] == 3
