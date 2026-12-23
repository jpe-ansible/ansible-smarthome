"""Tests for Home Assistant to Nautobot device synchronization (ORM & WS phase).

These tests verify the behavior of the ORM and WebSocket phase of the Smart Home
SSoT job, ensuring that custom fields are stamped correctly, devices are flipped
offline when no longer active in Home Assistant, and WebSocket fetches work properly.
"""
from __future__ import annotations

import re
import sys
import types

import pytest
from nautobot_smart_home_seed_support import (
    FIXTURE_PAYLOADS,
    JOB_PATH,
    STUB_MODULES,
    FakeDeviceManager,
    FakeLogger,
    Record,
    _emit,
    _install_websocket_stub,
    _smart_home_record,
    load_job,
)


@pytest.fixture(autouse=True)
def _isolated_stub_modules():
    """Tear this file's stub modules down after every test."""
    yield
    for name in STUB_MODULES:
        sys.modules.pop(name, None)


def test_target_queryset_is_scoped_to_the_smart_home_role() -> None:
    """The target adapter only ever diffs smart-home-role devices."""
    module = load_job([])

    module.SmartHomeDeviceModel.get_queryset()

    assert FakeDeviceManager.filter_calls == [{"role__name": "smart-home"}], (
        FakeDeviceManager.filter_calls
    )


def test_custom_fields_are_stamped_and_untracked_devices_flip_offline() -> None:
    """Active devices get area/id/MAC; a dropped device flips to Offline."""
    active = _smart_home_record(custom_field_data={"ha_device_id": "lamp0001"})
    dropped = _smart_home_record(
        name="Old Radio",
        custom_field_data={"ha_device_id": "radio003"},
    )
    manual = _smart_home_record(
        name="Manual Entry",
        custom_field_data={},
    )
    module = load_job([active, dropped, manual])
    logger = FakeLogger()
    adapter = module.SmartHomeSourceAdapter(
        job=types.SimpleNamespace(logger=logger), payloads=FIXTURE_PAYLOADS
    )
    adapter.load()
    job = types.SimpleNamespace(
        logger=logger,
        dryrun=False,
        source_adapter=adapter,
        _active_ha_device_ids=set(adapter.active_device_ids),
    )

    module.SyncSmartHomeDevices._stamp_custom_fields_and_flip_offline(job)

    assert active.custom_field_data["ha_area"] == "Living Room"
    assert active.custom_field_data["mac_address"] == "00:00:5e:00:53:01"
    assert active.custom_field_data["ha_device_id"] == "lamp0001"
    assert active.saves, "the active device's custom fields must be written"
    assert dropped.status.name == "Offline"
    assert dropped.saves, "the dropped device's status must be written"
    assert manual.custom_field_data == {"ha_device_id": ""} or not manual.saves, (
        "a Device without ha_device_id is not this job's to touch"
    )
    assert not manual.saves
    messages = " | ".join(logger.messages("info"))
    assert "no longer active in Home Assistant" in messages, messages


def test_new_device_is_stamped_and_second_sync_does_not_create_duplicate() -> None:
    """A DiffSync-created row gets identity before the next source load."""
    # Keep this empty store truthy through load_job's test-stub setup so the
    # fake ORM manager retains the same list that the simulated sync updates.
    store = [None]
    module = load_job(store)
    store.clear()
    logger = FakeLogger()
    payloads = {
        "areas": FIXTURE_PAYLOADS["areas"],
        "devices": [FIXTURE_PAYLOADS["devices"][0]],
        "entities": FIXTURE_PAYLOADS["entities"][:1],
        "states": FIXTURE_PAYLOADS["states"][:1],
    }

    def sync_creates(adapter) -> None:
        """Apply DiffSync creates with initially empty custom fields."""
        for model in adapter.added:
            if any(device.name == model.name for device in store):
                continue
            store.append(
                _smart_home_record(
                    name=model.name,
                    role=Record(name=model.role__name),
                    device_type=Record(model=model.device_type__model),
                    location=Record(name=model.location__name),
                    status=Record(name=model.status__name),
                    custom_field_data={},
                )
            )

    adapter = module.SmartHomeSourceAdapter(
        job=types.SimpleNamespace(logger=logger), payloads=payloads
    )
    adapter.load()
    sync_creates(adapter)
    created = store[0]
    job = types.SimpleNamespace(
        logger=logger,
        dryrun=False,
        source_adapter=adapter,
        _active_ha_device_ids=set(adapter.active_device_ids),
    )

    module.SyncSmartHomeDevices._stamp_custom_fields_and_flip_offline(job)

    assert created.custom_field_data == {
        "ha_device_id": "lamp0001",
        "ha_area": "Living Room",
        "mac_address": "00:00:5e:00:53:01",
    }
    assert created.saves, "the new Device's custom fields must be written"

    second_adapter = module.SmartHomeSourceAdapter(
        job=types.SimpleNamespace(logger=logger), payloads=payloads
    )
    second_adapter.load()
    sync_creates(second_adapter)

    assert len(store) == 1, "a second sync must match the stamped Device"
    assert second_adapter.added[0].name == created.name


def test_dry_run_writes_nothing_in_the_orm_phase() -> None:
    """A dry run reports the phase but never stamps or flips."""
    active = _smart_home_record()
    module = load_job([active])
    logger = FakeLogger()
    adapter = module.SmartHomeSourceAdapter(
        job=types.SimpleNamespace(logger=logger), payloads=FIXTURE_PAYLOADS
    )
    adapter.load()
    job = types.SimpleNamespace(
        logger=logger,
        dryrun=True,
        source_adapter=adapter,
        _active_ha_device_ids=set(adapter.active_device_ids),
    )

    module.SyncSmartHomeDevices._stamp_custom_fields_and_flip_offline(job)

    assert active.custom_field_data == {"ha_device_id": "lamp0001"}
    assert not active.saves


def test_websocket_fetch_handshake_and_commands() -> None:
    """The fetch authenticates, runs the four commands, and skips events."""
    connections: list[dict] = []
    connection = _install_websocket_stub(
        [
            {"type": "auth_required"},
            {"type": "auth_ok"},
            # An unsolicited event between the request and its result must
            # not be mistaken for the answer.
            {"type": "event", "event": {"some": "payload"}},
            {"id": 1, "type": "result", "success": True, "result": FIXTURE_PAYLOADS["devices"]},
            {"id": 2, "type": "result", "success": True, "result": FIXTURE_PAYLOADS["entities"]},
            {"id": 3, "type": "result", "success": True, "result": FIXTURE_PAYLOADS["areas"]},
            {"id": 4, "type": "result", "success": True, "result": FIXTURE_PAYLOADS["states"]},
        ],
        connections,
    )
    module = load_job([])

    payloads = module.fetch_ha_payloads(
        remote_url="https://example.invalid", token="made-up-token"
    )

    assert payloads == FIXTURE_PAYLOADS
    assert connections == [
        {
            "url": "wss://example.invalid/api/websocket",
            "timeout": 30,
        }
    ], connections
    assert connection.sent[0] == {"type": "auth", "access_token": "made-up-token"}
    assert [message["type"] for message in connection.sent[1:]] == [
        command
        for _key, command in (
            ("devices", "config/device_registry/list"),
            ("entities", "config/entity_registry/list"),
            ("areas", "config/area_registry/list"),
            ("states", "get_states"),
        )
    ]
    assert [message["id"] for message in connection.sent[1:]] == [1, 2, 3, 4]
    assert connection.closed


def test_websocket_fetch_reports_auth_failure() -> None:
    """A rejected token raises a clear error without echoing the token."""
    _install_websocket_stub(
        [{"type": "auth_required"}, {"type": "auth_invalid", "message": "Invalid"}],
        [],
    )
    module = load_job([])

    try:
        module.fetch_ha_payloads(
            remote_url="http://example.invalid", token="made-up-token"
        )
    except ValueError as exc:
        assert "rejected the access token" in str(exc), str(exc)
    else:
        raise AssertionError("an auth_invalid verdict must fail the fetch")


def test_websocket_url_follows_the_integration_scheme() -> None:
    """https becomes wss, http becomes ws, trailing slashes are tolerated."""
    module = load_job([])

    assert module._ha_websocket_url("https://example.invalid") == (
        "wss://example.invalid/api/websocket"
    )
    assert module._ha_websocket_url("http://example.invalid/") == (
        "ws://example.invalid/api/websocket"
    )


def test_no_url_or_token_literal_in_job_file() -> None:
    """The job file names no instance and carries no token-shaped literal.

    The connection is entirely described by the ExternalIntegration, so no
    URL with a host and no long credential-shaped run of characters may
    appear in the source. (``websocket-client``-style module paths and the
    command names are not URLs.)
    """
    text = JOB_PATH.read_text(encoding="utf-8")

    assert not re.search(r"https?://[^\s\"'\)]+", text), "an URL literal leaked"
    for scheme in ("wss", "ws"):
        assert scheme + "://" not in text, "an URL literal leaked"
    assert not re.search(r"\b[A-Za-z0-9_\-]{48,}\b", text), (
        "a token-shaped literal leaked"
    )
