"""Pydantic models for Mender Management API resources.

Models are deliberately tolerant (``extra="allow"``): the Mender API adds fields
over time and an SDK should not break when the server returns more than it knows.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class _Model(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)


class DeviceStatus(str, Enum):
    """Authentication status of a device (device-auth service)."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    PREAUTHORIZED = "preauthorized"
    NOAUTH = "noauth"


class AuthSet(_Model):
    """A device's identity + public key pair awaiting or holding authorization."""

    id: str
    pubkey: str | None = None
    identity_data: dict[str, Any] = Field(default_factory=dict)
    status: DeviceStatus | str | None = None
    ts: datetime | None = None


class Device(_Model):
    """A device as seen by the device-auth service."""

    id: str
    identity_data: dict[str, Any] = Field(default_factory=dict)
    status: DeviceStatus | str | None = None
    created_ts: datetime | None = None
    updated_ts: datetime | None = None
    auth_sets: list[AuthSet] = Field(default_factory=list)
    decommissioning: bool = False


class Attribute(_Model):
    """A single inventory attribute reported by (or set on) a device."""

    name: str
    value: Any = None
    scope: str | None = None
    description: str | None = None


class InventoryDevice(_Model):
    """A device as seen by the inventory service."""

    id: str
    attributes: list[Attribute] = Field(default_factory=list)
    updated_ts: datetime | None = None

    def attribute(self, name: str, scope: str | None = None) -> Any:
        """Return the value of attribute ``name`` (optionally within ``scope``), or ``None``."""
        for attr in self.attributes:
            if attr.name == name and (scope is None or attr.scope == scope):
                return attr.value
        return None


class Deployment(_Model):
    """A deployment of an artifact to a set of devices."""

    id: str
    name: str
    artifact_name: str
    status: str | None = None
    created: datetime | None = None
    finished: datetime | None = None
    device_count: int | None = None
    artifacts: list[str] = Field(default_factory=list)
    type: str | None = None


class ArtifactInfo(_Model):
    format: str | None = None
    version: int | None = None


class Artifact(_Model):
    """An uploaded Mender Artifact."""

    id: str
    name: str
    description: str | None = None
    device_types_compatible: list[str] = Field(default_factory=list)
    info: ArtifactInfo | None = None
    signed: bool | None = None
    size: int | None = None
    modified: datetime | None = None


class NewDeployment(_Model):
    """Request body for creating a deployment."""

    name: str
    artifact_name: str
    devices: list[str] | None = None
    all_devices: bool | None = None
    group: str | None = None
    retries: int | None = None
