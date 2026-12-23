"""DiffSync models and helper functions for the Home Assistant SSoT job.

Device models, adapters, and helper functions extracted from the main job
file so it stays under the token limit. This module contains:

- SmartHomeDeviceModel: DiffSync model for smart-home devices
- SmartHomeNautobotAdapter: Target adapter scoped to smart-home role
- SmartHomeSourceAdapter: Source adapter that loads from Home Assistant payloads
- Helper functions: ensure_smart_home_fields, _manufacturer, _display_name, etc.

The helpers implement the active-only rule and name uniqueness logic described
in the main job file's docstring.
"""
from __future__ import annotations

from diffsync import Adapter
from nautobot.dcim.models import Device
from nautobot_ssot.contrib import NautobotAdapter

from .ssot_smart_home_common import (
    LOCATION_NAME,
    MANUFACTURER,
    STATUS_ACTIVE,
    AdditiveNautobotModel,
    ensure_device_type,
    ensure_location,
    ensure_role,
)

# Entity states that mean "this entity is not reporting".
DEAD_STATES = ("unavailable", "unknown")
SERVICE_ENTRY_TYPE = "service"
OFFLINE_STATUS = "Offline"
# Custom fields this job owns on Device.
AREA_FIELD = "ha_area"
DEVICE_ID_FIELD = "ha_device_id"
MAC_FIELD = "mac_address"
CUSTOM_FIELDS = {
    DEVICE_ID_FIELD: "Home Assistant Device ID",
    AREA_FIELD: "Home Assistant Area",
    MAC_FIELD: "Primary MAC Address",
}
# Suffix length when a display name has to be made unique.
NAME_SUFFIX_LENGTH = 8
SMART_HOME_ROLE = "smart-home"
DEFAULT_DEVICE_TYPE = "smart-home-device"


def ensure_smart_home_fields():
    """Idempotently ensure the smart-home Device custom fields exist.

    Runs via the ORM before any row is written, keyed by ``key`` so re-running
    never duplicates. Text-typed: area names, Home Assistant ids and MAC
    addresses are read back as strings.
    """
    from django.contrib.contenttypes.models import ContentType
    from nautobot.extras.models import CustomField

    fields = {}
    for key, label in CUSTOM_FIELDS.items():
        field, _ = CustomField.objects.get_or_create(
            key=key, defaults={"label": label, "type": "text"}
        )
        field.content_types.add(ContentType.objects.get_for_model(Device))
        fields[key] = field
    return fields


def _manufacturer(device: dict) -> str:
    """The device's manufacturer, falling back to the shared ``Generic``."""
    return str(device.get("manufacturer") or "").strip() or MANUFACTURER


def _display_name(device: dict) -> str:
    """The user-facing name Home Assistant shows, or empty when neither set."""
    return str(device.get("name_by_user") or device.get("name") or "").strip()


def _primary_mac(connections) -> str:
    """The first ``mac`` connection address, lowercased; empty when absent."""
    for entry in connections or []:
        if len(entry) > 1 and str(entry[0]).lower() == "mac":
            return str(entry[1]).strip().lower()
    return ""


def _entity_is_live(entity: dict, states_by_id: dict) -> bool:
    """A registry entity is live when enabled and actually reporting."""
    if entity.get("disabled_by"):
        return False
    state = states_by_id.get(entity.get("entity_id"))
    return state is not None and str(state.get("state")) not in DEAD_STATES


def _skip_reason(device: dict, entities_by_device: dict, states_by_id: dict):
    """Why this device is not synced, or None when it passes the active rule."""
    if device.get("disabled_by"):
        return f"disabled_by is set ({device['disabled_by']})"
    if device.get("entry_type") == SERVICE_ENTRY_TYPE:
        return "entry_type is 'service'"
    entities = entities_by_device.get(str(device.get("id") or ""), [])
    if not entities:
        return "no entities in the entity registry"
    if not any(_entity_is_live(entity, states_by_id) for entity in entities):
        return (
            f"all {len(entities)} of its entities are disabled or report "
            "unavailable/unknown"
        )
    return None


def _unique_name(label: str, device_id: str, used_names: set) -> str:
    """Return a display name no synced Device already uses.

    ``name_by_user`` or ``name``; when Home Assistant recorded neither, the
    device id stands in so an unnamed device still lands in the inventory.
    A collision — two Home Assistant devices with the same label, or a name
    a Device of ANOTHER role already holds, which Nautobot would reject — is
    resolved deterministically with the short id, full id, then a counter.
    """
    base = label or f"ha-device-{device_id[:NAME_SUFFIX_LENGTH]}"

    def is_taken(name: str) -> bool:
        return name in used_names or Device.objects.filter(name=name).exists()

    if not is_taken(base):
        return base

    candidate = f"{base} ({device_id[:NAME_SUFFIX_LENGTH]})"
    if not is_taken(candidate):
        return candidate

    candidate = f"{base} ({device_id})"
    if not is_taken(candidate):
        return candidate

    counter = 2
    while True:
        candidate = f"{base} ({device_id} {counter})"
        if not is_taken(candidate):
            return candidate
        counter += 1


class SmartHomeDeviceModel(AdditiveNautobotModel):
    """DiffSync model mirroring a Nautobot Device for a smart-home device.

    Scoped to smart-home-role devices so the target adapter only ever loads
    (and thus only ever updates) the devices this job owns — the other seed
    jobs own the rest. The Home Assistant specifics (area, device id, MAC)
    are NOT DiffSync attributes; they are stamped in the job's ORM phase,
    like the guest ``vmid`` field is in ``ssot_virtualization``.
    """

    @classmethod
    def get_queryset(cls):
        """Load only smart-home-role devices into the target adapter."""
        return Device.objects.filter(role__name=SMART_HOME_ROLE)

    _model = Device
    _modelname = "device"
    _identifiers = ("name",)
    _attributes = ("role__name", "device_type__model", "location__name", "status__name")

    name: str
    role__name: str
    device_type__model: str
    location__name: str
    status__name: str


class SmartHomeNautobotAdapter(NautobotAdapter):
    """Target adapter: loads existing smart-home Devices from the Nautobot ORM.

    Scoping lives on ``SmartHomeDeviceModel.get_queryset`` (smart-home role
    only), so this adapter only diffs devices this job owns.
    """

    top_level = ("device",)
    device = SmartHomeDeviceModel


class SmartHomeSourceAdapter(Adapter):
    """Source adapter: builds Device models from the Home Assistant payloads."""

    top_level = ("device",)
    device = SmartHomeDeviceModel

    def __init__(self, *args, job=None, payloads=None, **kwargs):
        """Store the owning Job and the fetched payloads."""
        super().__init__(*args, **kwargs)
        self.job = job
        self.payloads = payloads or {}
        self.active_device_ids: set = set()
        self.emitted_device_ids_by_name: dict = {}

    def load(self) -> None:
        """Populate Device models from the Home Assistant payloads (active only).

        Existing Devices are matched by ``ha_device_id`` and keep their
        recorded name, DeviceType and Location — see the module docstring for
        why a name-keyed match cannot work here. Only a device Nautobot does
        not have yet gets the Home Assistant model and the default location.
        Status stays managed: a device that passes the active rule is
        expected to be Active, and that is an assertion this job is entitled
        to make (an inactive one is flipped to Offline by the ORM phase, not
        silently carried as Active).
        """
        ensure_location()
        ensure_role(SMART_HOME_ROLE, Device)
        ensure_smart_home_fields()
        self.active_device_ids.clear()
        self.emitted_device_ids_by_name.clear()
        devices = self.payloads.get("devices") or []
        entities = self.payloads.get("entities") or []
        areas = self.payloads.get("areas") or []
        states = self.payloads.get("states") or []

        entities_by_device: dict = {}
        for entity in entities:
            device_id = str(entity.get("device_id") or "")
            if device_id:
                entities_by_device.setdefault(device_id, []).append(entity)
        states_by_id = {
            str(state.get("entity_id")): state
            for state in states
            if state.get("entity_id")
        }
        area_names = {
            str(area.get("area_id")): str(area.get("name") or "")
            for area in areas
            if area.get("area_id")
        }
        self.area_names = area_names

        curated = {}
        for existing in Device.objects.filter(role__name=SMART_HOME_ROLE).select_related(
            "device_type", "location"
        ):
            device_id = existing.custom_field_data.get(DEVICE_ID_FIELD)
            if device_id:
                curated[str(device_id)] = existing

        active_devices = []
        for device in devices:
            device_id = str(device.get("id") or "")
            if not device_id:
                self.job.logger.info(
                    "Skipping a Home Assistant device with no id: %s", device
                )
                continue
            reason = _skip_reason(device, entities_by_device, states_by_id)
            if reason:
                self.job.logger.info(
                    "Skipping Home Assistant device %r: %s",
                    _display_name(device) or device_id,
                    reason,
                )
                continue
            self.active_device_ids.add(device_id)
            active_devices.append((device, device_id))

        # Reserve the existing Devices' recorded names BEFORE any new device
        # picks, so load order can never hand a recorded name away: the
        # matched Device is emitted under that name regardless of the order
        # its Home Assistant entry happens to arrive in.
        used_names = {
            curated[device_id].name
            for _device, device_id in active_devices
            if device_id in curated
        }

        for device, device_id in active_devices:
            existing = curated.get(device_id)
            if existing is not None:
                # Already reserved by the pre-seed above.
                name = existing.name
                model = getattr(existing.device_type, "model", None)
                location_name = getattr(existing.location, "name", None)
                derived = _display_name(device)
                if derived and derived != name:
                    self.job.logger.info(
                        "Home Assistant now calls %r %r; keeping the recorded "
                        "name (this job never renames)",
                        name,
                        derived,
                    )
                if model is None:
                    model = str(device.get("model") or "").strip() or DEFAULT_DEVICE_TYPE
                    ensure_device_type(model, _manufacturer(device))
                if location_name is None:
                    location_name = LOCATION_NAME
            else:
                name = _unique_name(_display_name(device), device_id, used_names)
                # Reserve it even though no Device exists yet: a later entry
                # in the same run must not take this name too.
                used_names.add(name)
                model = str(device.get("model") or "").strip() or DEFAULT_DEVICE_TYPE
                location_name = LOCATION_NAME
                ensure_device_type(model, _manufacturer(device))
            self.add(
                self.device(
                    name=name,
                    role__name=SMART_HOME_ROLE,
                    device_type__model=model,
                    location__name=location_name,
                    status__name=STATUS_ACTIVE,
                )
            )
            self.emitted_device_ids_by_name[name] = device_id
