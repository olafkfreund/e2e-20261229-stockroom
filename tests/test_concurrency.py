"""Concurrency tests: simultaneous outbound movements must never oversell stock."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, List

import httpx
import pytest
from fastapi.testclient import TestClient

from tests.conftest import LiveServer

INITIAL_STOCK = 10
WORKERS = 25
BARRIER_TIMEOUT = 30.0
REQUEST_TIMEOUT = 30.0


def _assert_outcome(statuses: List[int], on_hand: int, history: list) -> None:
    assert statuses.count(201) == INITIAL_STOCK, statuses
    assert statuses.count(409) == WORKERS - INITIAL_STOCK, statuses
    assert len(statuses) == WORKERS
    assert on_hand == 0
    # One inbound movement for the initial stock plus one per successful withdrawal.
    assert len(history) == INITIAL_STOCK + 1
    assert sum(m["change"] for m in history) == 0
    assert all(m["balance"] >= 0 for m in history)


def _run_simultaneously(post_one: Callable[[], int]) -> List[int]:
    """Run ``post_one`` in WORKERS threads released together by a barrier."""
    barrier = threading.Barrier(WORKERS)

    def _worker() -> int:
        barrier.wait(timeout=BARRIER_TIMEOUT)
        return post_one()

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = [pool.submit(_worker) for _ in range(WORKERS)]
        return [f.result() for f in futures]


@pytest.mark.parametrize("round_no", range(3))
def test_live_server_concurrent_withdrawals_never_oversell(
    live_server: LiveServer, round_no: int
) -> None:
    base = live_server.base_url
    sku = f"RACE-{round_no}"
    with httpx.Client(base_url=base, timeout=REQUEST_TIMEOUT) as setup:
        resp = setup.post("/api/parts", json={"sku": sku, "name": "Race part"})
        assert resp.status_code == 201, resp.text
        resp = setup.post(
            f"/api/parts/{sku}/movements",
            json={"change": INITIAL_STOCK, "reason": "initial stock"},
        )
        assert resp.status_code == 201, resp.text

    def _post_one() -> int:
        # A separate client (and connection) per worker, as real callers would have.
        with httpx.Client(base_url=base, timeout=REQUEST_TIMEOUT) as worker_client:
            resp = worker_client.post(
                f"/api/parts/{sku}/movements", json={"change": -1, "reason": "pick"}
            )
            return resp.status_code

    statuses = _run_simultaneously(_post_one)

    with httpx.Client(base_url=base, timeout=REQUEST_TIMEOUT) as check:
        part = check.get(f"/api/parts/{sku}")
        assert part.status_code == 200, part.text
        history = check.get(f"/api/parts/{sku}/movements", params={"limit": 100})
        assert history.status_code == 200, history.text
    _assert_outcome(statuses, part.json()["on_hand"], history.json())


def test_in_process_concurrent_withdrawals_never_oversell(
    client: TestClient, make_part: Callable[..., dict]
) -> None:
    make_part("RACE-IP", stock=INITIAL_STOCK)

    def _post_one() -> int:
        resp = client.post(
            "/api/parts/RACE-IP/movements", json={"change": -1, "reason": "pick"}
        )
        return resp.status_code

    statuses = _run_simultaneously(_post_one)

    part = client.get("/api/parts/RACE-IP")
    assert part.status_code == 200, part.text
    history = client.get("/api/parts/RACE-IP/movements", params={"limit": 100})
    assert history.status_code == 200, history.text
    _assert_outcome(statuses, part.json()["on_hand"], history.json())
