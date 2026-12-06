"""Unit tests for Pydantic models."""

from __future__ import annotations

from mender import Attribute, Device, DeviceStatus, InventoryDevice, NewDeployment


def test_models_tolerate_unknown_fields() -> None:
    device = Device.model_validate(
        {"id": "dev-1", "status": "accepted", "future_server_field": {"nested": True}}
    )
    assert device.id == "dev-1"
    assert device.status == DeviceStatus.ACCEPTED
    assert device.model_extra == {"future_server_field": {"nested": True}}


def test_inventory_device_attribute_lookup() -> None:
    inv = InventoryDevice(
        id="dev-1",
        attributes=[
            Attribute(name="os", value="Linux", scope="inventory"),
            Attribute(name="os", value="Debian", scope="system"),
        ],
    )
    assert inv.attribute("os") == "Linux"
    assert inv.attribute("os", scope="system") == "Debian"
    assert inv.attribute("os", scope="missing") is None
    assert inv.attribute("nonexistent") is None


def test_new_deployment_excludes_none_fields() -> None:
    payload = NewDeployment(name="rel", artifact_name="art-1", group="canary")
    assert payload.model_dump(exclude_none=True) == {
        "name": "rel",
        "artifact_name": "art-1",
        "group": "canary",
    }
