"""Shared pytest fixtures for the Stockroom test suite."""

from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, Iterator, Optional

import httpx
import pytest
from fastapi.testclient import TestClient

from stockroom.app import create_app

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STARTUP_TIMEOUT = 15.0


@pytest.fixture
def db_path(tmp_path: Path) -> str:
    """Path to a fresh SQLite database file for one test."""
    return str(tmp_path / "test.db")


@pytest.fixture
def client(db_path: str) -> Iterator[TestClient]:
    """In-process API client bound to the per-test database."""
    with TestClient(create_app(db_path)) as test_client:
        yield test_client


@pytest.fixture
def make_part(client: TestClient) -> Callable[..., dict]:
    """Create a part, optionally giving it initial stock via an inbound movement.

    Returns the part as reported by ``GET /api/parts/{sku}`` after setup.
    """

    def _make_part(
        sku: str, name: Optional[str] = None, reorder_level: int = 0, stock: int = 0
    ) -> dict:
        resp = client.post(
            "/api/parts",
            json={"sku": sku, "name": name or f"Part {sku}", "reorder_level": reorder_level},
        )
        assert resp.status_code == 201, resp.text
        part = resp.json()
        if stock:
            resp = client.post(
                f"/api/parts/{part['sku']}/movements",
                json={"change": stock, "reason": "initial stock"},
            )
            assert resp.status_code == 201, resp.text
            resp = client.get(f"/api/parts/{part['sku']}")
            assert resp.status_code == 200, resp.text
            part = resp.json()
        return part

    return _make_part


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class LiveServer:
    """A real ``python -m stockroom`` process listening on localhost."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self.port = _free_port()
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.log_path = Path(db_path).with_suffix(".server.log")
        self.proc: Optional[subprocess.Popen] = None

    def start(self) -> None:
        # Log to a file rather than a pipe so a chatty server can never block.
        with open(self.log_path, "ab") as log:
            self.proc = subprocess.Popen(
                [sys.executable, "-m", "stockroom", "--port", str(self.port), "--db", self.db_path],
                cwd=str(PROJECT_ROOT),
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        deadline = time.monotonic() + STARTUP_TIMEOUT
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                code = self.proc.returncode
                self.proc = None
                raise RuntimeError(f"stockroom exited early ({code}):\n{self._log_tail()}")
            try:
                if httpx.get(f"{self.base_url}/health", timeout=1.0).status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.1)
        self.stop()
        raise RuntimeError(
            f"stockroom did not become healthy within {STARTUP_TIMEOUT}s:\n{self._log_tail()}"
        )

    def stop(self) -> None:
        proc, self.proc = self.proc, None
        if proc is None or proc.poll() is not None:
            return
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)

    def restart(self) -> None:
        """Stop the server and start it again on the same port and database."""
        self.stop()
        self.start()

    def _log_tail(self, lines: int = 40) -> str:
        try:
            text = self.log_path.read_text(errors="replace")
        except OSError:
            return ""
        return "\n".join(text.splitlines()[-lines:])


@pytest.fixture
def live_server(db_path: str) -> Iterator[LiveServer]:
    """Run the server as a subprocess; restartable against the same database."""
    server = LiveServer(db_path)
    server.start()
    try:
        yield server
    finally:
        server.stop()
