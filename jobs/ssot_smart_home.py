"""SSoT Data Source job: Home Assistant smart-home devices.

Source of truth: the live Home Assistant WebSocket API — the device, entity
and area registries plus the current entity states. The connection is
described by a Nautobot ExternalIntegration (its ``remote_url`` is the Home
Assistant base URL) whose SecretsGroup carries the long-lived access token as
a ``token`` Secret with ``HTTP`` access type; the job input is an ObjectVar
selecting that ExternalIntegration, and no URL or token appears anywhere in
this file. Active devices DiffSync into Nautobot Devices with role
``smart-home``.

Active-only rule: a device is skipped — at info level, with the reason — when
it is disabled (``disabled_by`` set), when its ``entry_type`` is ``service``,
or when every one of its registry entities is disabled or reports
``unavailable``/``unknown``. A device with no registry entities has no signal
of activity and is skipped too.

Mapping: Manufacturer = the device's manufacturer (fallback ``Generic``);
DeviceType = its model (fallback ``smart-home-device``); Role =
``smart-home``; Location = the shared ``homelab`` default the other jobs use.
Device name = ``name_by_user`` or ``name``, made unique. The area name,
device id and primary MAC (from ``connections``) ride in the ``ha_area``,
``ha_device_id`` and ``mac_address`` custom fields, ensured here with
the job's other prerequisites.

Additive: like every sibling seed job this job creates and updates and never
deletes — but unlike them it knows which devices it owns (``ha_device_id``).
A tracked device that no longer passes the active rule is flipped to status
``Offline`` in an ORM phase after the sync instead of being left Active or
removed; a device that becomes active again is flipped back by the ordinary
DiffSync status update, which stays managed.

Matching is by ``ha_device_id``, not by name. Home Assistant users rename
devices freely, and these models are identified by name alone (``delete`` is
a no-op), so a name-keyed match would turn every rename into a stranded
duplicate beside the new name. An existing Device therefore also KEEPS its
recorded name, DeviceType and Location — Home Assistant's copies are seeded
only for a device Nautobot does not have yet, the same curated-field rule
``ssot_nodes`` applies to the nodes.

The target adapter loads only role ``smart-home`` Devices, so this job never
diffs (and with delete suppressed, can never delete) Devices owned by the
other seed jobs.

Live-validation notes: the ExternalIntegration field names (``remote_url``,
``secrets_group``, ``timeout``) and the WebSocket command
types (``config/{device,entity,area}_registry/list``, ``get_states``, the
``auth`` handshake and the ``result`` envelope) are read from Home
Assistant's ``websocket_api`` and ``config`` components and Nautobot 3.x;
``websocket-client`` is installed into the venv by ``nautobot_pip_packages``.
"""
from __future__ import annotations

from nautobot.apps.jobs import ObjectVar, register_jobs
from nautobot.dcim.models import Device
from nautobot.extras.models import ExternalIntegration
from nautobot_ssot.jobs.base import DataMapping, DataSource

from .ssot_smart_home_fetch import _ha_websocket_url, fetch_ha_payloads
from .ssot_smart_home_models import (
    AREA_FIELD,
    DEVICE_ID_FIELD,
    MAC_FIELD,
    OFFLINE_STATUS,
    SMART_HOME_ROLE,
    SmartHomeDeviceModel,
    SmartHomeNautobotAdapter,
    SmartHomeSourceAdapter,
    _primary_mac,
)

__all__ = ["SmartHomeDeviceModel", "_ha_websocket_url"]


class SyncSmartHomeDevices(DataSource):
    """Sync active Home Assistant devices into Nautobot Devices."""

    external_integration = ObjectVar(
        model=ExternalIntegration,
        queryset=ExternalIntegration.objects.all(),
        display_field="display",
        required=True,
        label="Home Assistant Instance",
        description=(
            "ExternalIntegration whose remote_url is the Home Assistant base "
            "URL and whose SecretsGroup carries the access token (token "
            "Secret, HTTP access type)."
        ),
    )

    class Meta:
        """Job metadata."""

        name = "SSoT: Smart Home (Home Assistant devices)"
        data_source = "Home Assistant"
        data_target = "Nautobot"
        description = "DiffSync active Home Assistant devices into Nautobot Devices."
        has_sensitive_variables = False

    @classmethod
    def config_information(cls):
        """Dictionary describing the configuration of this DataSource."""
        return {"Instances": "Found in Extensibility -> External Integrations menu."}

    @classmethod
    def data_mappings(cls):
        """List describing the data mappings involved in this DataSource."""
        return (
            DataMapping("Manufacturer", "", "Manufacturer", "dcim.manufacturer"),
            DataMapping("Device model", "", "DeviceType", "dcim.device_type"),
            DataMapping("Area", "", "Custom field", "extras.custom_field.ha_area"),
            DataMapping("Device", "", "Device", "dcim.device"),
        )

    def run(self, external_integration, *args, **kwargs):
        """Bind the selected ExternalIntegration, sync, then run the ORM phase."""
        self.external_integration = external_integration
        super().run(*args, **kwargs)
        self._stamp_custom_fields_and_flip_offline()

    def load_source_adapter(self) -> None:
        """Connect to Home Assistant, then load the source adapter."""
        integration = self.external_integration
        secrets_group = integration.secrets_group
        if secrets_group is None:
            raise ValueError(
                f"The ExternalIntegration {integration.name!r} has no "
                "SecretsGroup. Attach one that carries the Home Assistant "
                "access token as a token Secret."
            )
        from nautobot.extras.choices import (
            SecretsGroupAccessTypeChoices,
            SecretsGroupSecretTypeChoices,
        )

        token = secrets_group.get_secret_value(
            access_type=SecretsGroupAccessTypeChoices.TYPE_HTTP,
            secret_type=SecretsGroupSecretTypeChoices.TYPE_TOKEN,
        )
        payloads = fetch_ha_payloads(
            remote_url=integration.remote_url,
            token=token,
            timeout=integration.timeout if integration.timeout else 30,
        )
        self.source_adapter = SmartHomeSourceAdapter(job=self, payloads=payloads)
        self.source_adapter.load()
        self._active_ha_device_ids = set(self.source_adapter.active_device_ids)

    def load_target_adapter(self) -> None:
        """Load the Nautobot target adapter (smart-home-role Devices only)."""
        self.target_adapter = SmartHomeNautobotAdapter(job=self)
        self.target_adapter.load()

    def _stamp_custom_fields_and_flip_offline(self) -> None:
        """Stamp the Home Assistant custom fields; flip untracked devices Offline.

        ORM (not DiffSync), like the sibling jobs' primary-IP phases: the
        custom fields are the generic path this job keeps out of its DiffSync
        models, and the Offline flip is the one change DiffSync cannot
        express at all — delete is suppressed, so a device that dropped out
        of the active set arrives as an unmatched target that DiffSync must
        leave alone, not a diff to apply. Flipping instead of deleting keeps
        the ``ha_device_id`` mapping intact for the day the device returns.

        A smart-home Device with no ``ha_device_id`` is stamped only when its
        name was emitted by this run's source adapter. Other Devices are not
        this job's to touch.
        """
        if getattr(self, "dryrun", False):
            self.logger.info(
                "Dry run: custom-field stamps and Offline flips are not applied."
            )
            return
        from django.contrib.contenttypes.models import ContentType
        from nautobot.extras.models import Status

        devices = self.source_adapter.payloads.get("devices") or []
        area_names = getattr(self.source_adapter, "area_names", {})
        emitted_device_ids_by_name = getattr(
            self.source_adapter, "emitted_device_ids_by_name", {}
        )
        # Per device: the area NAME comes from the device's area_id key into
        # the area registry, not from the device id itself.
        areas_by_device: dict = {}
        macs: dict = {}
        for device in devices:
            device_id = str(device.get("id") or "")
            areas_by_device[device_id] = area_names.get(
                str(device.get("area_id") or ""), ""
            )
            macs[device_id] = _primary_mac(device.get("connections"))
        active_ids = getattr(self, "_active_ha_device_ids", set())

        offline_status, _ = Status.objects.get_or_create(
            name=OFFLINE_STATUS, defaults={"color": "808080"}
        )
        offline_status.content_types.add(ContentType.objects.get_for_model(Device))

        for device in Device.objects.filter(role__name=SMART_HOME_ROLE):
            device_id = str(
                device.custom_field_data.get(DEVICE_ID_FIELD)
                or emitted_device_ids_by_name.get(device.name)
                or ""
            )
            if not device_id:
                continue
            if device_id not in active_ids:
                if device.status.name != OFFLINE_STATUS:
                    self.logger.info(
                        "Flipping Device %r to Offline: it is no longer active "
                        "in Home Assistant (it stays mapped via %s=%s)",
                        device.name,
                        DEVICE_ID_FIELD,
                        device_id,
                    )
                    device.status = offline_status
                    device.validated_save()
                continue
            desired = {
                DEVICE_ID_FIELD: device_id,
                AREA_FIELD: areas_by_device.get(device_id, ""),
                MAC_FIELD: macs.get(device_id, ""),
            }
            changed = {
                key: value
                for key, value in desired.items()
                if device.custom_field_data.get(key) != value
            }
            if changed:
                device.custom_field_data.update(changed)
                device.validated_save()


register_jobs(SyncSmartHomeDevices)
