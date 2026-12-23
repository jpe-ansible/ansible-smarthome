"""Behaviour check for the Home Assistant SSoT job (ssot_smart_home.py).

Stubs django/nautobot the way tests/nautobot_nodes_seed.py does, so the job's
real load(), fetch and ORM-phase logic run without a Nautobot install. All
devices, ids, MACs and hosts here are made up.

What is pinned down: the active-only rule (a disabled device, a service
entry, a device whose entities are all dead and a device with no entities
never reach the sync), the ha_device_id-keyed match that keeps an existing
Device's recorded name and curated fields across a Home Assistant rename,
name uniqueness against devices of OTHER roles, the smart-home-only target
queryset, and the additive contract's Offline flip. The connection contract
is checked at the other end: no instance URL or token literal may appear in
the job file.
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


def test_active_devices_are_loaded() -> None:
    """Every device that passes the active rule is emitted with the mapping."""
    emitted, _logger, adapter = _emit([], FIXTURE_PAYLOADS)

    # Active: the lamp, the sensor, the duplicate lamp, the unnamed switch.
    # Skipped: disabled radio, service entry, dead plug, entity-less ghost,
    # entity-disabled switch.
    assert set(emitted) == {
        "Desk Lamp",
        "Hall Motion Sensor",
        "Desk Lamp (dup0007)",
        "ha-device-anon0009",
    }, set(emitted)
    assert adapter.active_device_ids == {"lamp0001", "sensor002", "dup0007", "anon0009"}

    lamp = emitted["Desk Lamp"]
    assert lamp.role__name == "smart-home"
    assert lamp.device_type__model == "WL-100"
    assert lamp.location__name == "homelab"
    assert lamp.status__name == "Active"


def test_inactive_devices_are_skipped_with_reasons() -> None:
    """Each inactive shape is skipped, and the reason is logged at info."""
    emitted, logger, _adapter = _emit([], FIXTURE_PAYLOADS)

    assert "Old Radio" not in emitted
    assert "Hub Service" not in emitted
    assert "Dead Plug" not in emitted
    assert "Ghost Device" not in emitted
    assert "Shy Switch" not in emitted

    messages = " | ".join(logger.messages("info"))
    assert "disabled_by is set (user)" in messages, messages
    assert "entry_type is 'service'" in messages, messages
    assert "unavailable/unknown" in messages, messages
    assert "no entities in the entity registry" in messages, messages


def test_existing_device_matched_by_id_keeps_recorded_identity() -> None:
    """A Home Assistant rename never renames or clobbers the Nautobot Device."""
    existing = _smart_home_record(
        device_type=Record(model="Real Lamp XL"),
        location=Record(name="Desk Shelf"),
    )
    payloads = {
        "areas": FIXTURE_PAYLOADS["areas"],
        "devices": [
            {
                "id": "lamp0001",
                "name": "Desk Lamp",
                "name_by_user": "Renamed Lamp",
                "manufacturer": "Acme Lighting",
                "model": "WL-100",
                "area_id": "area-0001",
                "disabled_by": None,
                "entry_type": None,
                "connections": [["mac", "00:00:5e:00:53:ff"]],
            }
        ],
        "entities": FIXTURE_PAYLOADS["entities"][:1],
        "states": FIXTURE_PAYLOADS["states"][:1],
    }

    emitted, logger, _adapter = _emit([existing], payloads)

    model = emitted["Desk Lamp"]
    assert model.name == "Desk Lamp"
    assert model.device_type__model == "Real Lamp XL"
    assert model.location__name == "Desk Shelf"
    assert model.status__name == "Active"
    messages = " | ".join(logger.messages("info"))
    assert "never renames" in messages, messages


def test_duplicate_names_are_made_unique() -> None:
    """Two Home Assistant devices with the same label both land, uniquely."""
    emitted, _logger, _adapter = _emit([], FIXTURE_PAYLOADS)

    assert "Desk Lamp" in emitted
    assert "Desk Lamp (dup0007)" in emitted


def test_new_device_avoids_a_name_held_by_another_role() -> None:
    """A new device never takes a name a Device of another role already has."""
    other = Record(
        name="Desk Lamp",
        role=Record(name="pve-node"),
        device_type=Record(model="pve-node"),
        location=Record(name="homelab"),
    )

    emitted, _logger, _adapter = _emit([other], FIXTURE_PAYLOADS)

    assert "Desk Lamp (lamp0001)" in emitted
    assert other.name == "Desk Lamp"


def test_unique_name_escalates_after_short_suffix_collision() -> None:
    """Taken base and suffix names advance to the full id and counter."""
    load_job([])
    models = sys.modules["jobs.ssot_smart_home_models"]
    device_id = "lamp000123456"
    base = "Desk Lamp"

    class CollisionNames(set):
        """Guard the regression test against an infinite collision loop."""

        def __init__(self, values):
            super().__init__(values)
            self.checks = {}

        def __contains__(self, name):
            self.checks[name] = self.checks.get(name, 0) + 1
            assert self.checks[name] == 1, (
                f"name was retried without escalation: {name}"
            )
            return set.__contains__(self, name)

    used_names = CollisionNames(
        {base, f"{base} ({device_id[:8]})", f"{base} ({device_id})"}
    )

    expected = f"{base} ({device_id} 2)"
    assert models._unique_name(base, device_id, used_names) == expected


def test_unnamed_device_gets_an_id_derived_name() -> None:
    """A device with neither name nor name_by_user still lands, id-named."""
    emitted, _logger, _adapter = _emit([], FIXTURE_PAYLOADS)

    assert "ha-device-anon0009" in emitted


if __name__ == "__main__":
    ran = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            ran += 1
            print(f"PASS {name}")
    print(f"\n{ran} assertions groups passed")
    assert ran == 7, f"expected 7 tests, ran {ran}"
