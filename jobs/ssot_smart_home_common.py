"""Constants and prerequisite helpers for the smart-home job.

The job shares one Location with the jobs that seed the rest of the homelab.
Those jobs create it; this one only looks it up. ORM imports stay inside the
helpers so the module is importable without a configured Nautobot.
"""
from __future__ import annotations

from nautobot_ssot.contrib import NautobotModel

STATUS_ACTIVE = "Active"
LOCATION_NAME = "homelab"
MANUFACTURER = "Generic"


class AdditiveNautobotModel(NautobotModel):
    """A NautobotModel whose ``delete`` is a no-op: the job never removes a Device."""

    def delete(self):  # noqa: D102 - see class docstring
        return self


def ensure_location():
    """Return the shared Location, failing the job when it does not exist."""
    from nautobot.dcim.models import Location

    return Location.objects.get(name=LOCATION_NAME)


def ensure_device_type(model_name: str, manufacturer_name: str = ""):
    """Idempotently ensure a Manufacturer and its DeviceType (by model) exist."""
    from nautobot.dcim.models import DeviceType, Manufacturer

    manufacturer, _ = Manufacturer.objects.get_or_create(
        name=manufacturer_name or MANUFACTURER
    )
    device_type, _ = DeviceType.objects.get_or_create(
        model=model_name, manufacturer=manufacturer
    )
    return device_type


def ensure_role(name: str, *models):
    """Idempotently ensure a Role exists and covers the given content-type models."""
    from django.contrib.contenttypes.models import ContentType
    from nautobot.extras.models import Role

    role, _ = Role.objects.get_or_create(name=name)
    role.content_types.add(
        *[ContentType.objects.get_for_model(model) for model in models]
    )
    return role
