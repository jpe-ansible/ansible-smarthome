"""Compatibility re-exports for the Home Assistant SSoT test helpers."""
from __future__ import annotations

from nautobot_smart_home_seed_support_load import (  # noqa: F401
    JOB_PATH,
    STUB_MODULES,
    FakeDeviceManager,
    FakeLogger,
    FakeM2M,
    FakeQuerySet,
    FakeWebSocketConnection,
    Record,
    _Adapter,
    _device_cls,
    _emit,
    _install_stub_modules,
    _install_websocket_stub,
    _lookup,
    _Model,
    _smart_home_record,
    load_job,
    FIXTURE_PAYLOADS,  # noqa: F401 - re-exported for existing test imports
)
