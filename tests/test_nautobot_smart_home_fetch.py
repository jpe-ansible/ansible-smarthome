"""Unit tests for the Home Assistant WebSocket transport helpers."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HELPER_PATH = ROOT / "jobs/ssot_smart_home_fetch.py"
SPEC = importlib.util.spec_from_file_location("ssot_smart_home_fetch", HELPER_PATH)
assert SPEC is not None and SPEC.loader is not None
FETCH = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(FETCH)


class FakeConnection:
    """A connection that keeps receiving unrelated Home Assistant events."""

    def __init__(self) -> None:
        self.sent: list[str] = []
        self.timeouts: list[float] = []
        self.recv_count = 0

    def send(self, message: str) -> None:
        self.sent.append(message)

    def settimeout(self, timeout: float) -> None:
        self.timeouts.append(timeout)

    def recv(self) -> str:
        self.recv_count += 1
        return json.dumps({"id": 99, "type": "event"})


def test_ha_command_stops_after_its_absolute_deadline(monkeypatch) -> None:
    connection = FakeConnection()
    clock_values = iter((100.0, 100.0, 130.1))
    monkeypatch.setattr(FETCH, "monotonic", lambda: next(clock_values))

    with pytest.raises(TimeoutError, match="did not complete within 30 seconds"):
        FETCH._ha_command(connection, 1, "get_states", timeout=30)

    assert connection.sent == ['{"id": 1, "type": "get_states"}']
    assert connection.timeouts == [30.0]
    assert connection.recv_count == 1
