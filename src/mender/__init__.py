"""Typed Python SDK (sync + async) for the Mender Management API."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from mender.client import DEFAULT_SERVER_URL, AsyncMender, Mender
from mender.errors import AuthenticationError, MenderAPIError, MenderError, NotAuthenticatedError
from mender.models import (
    Artifact,
    ArtifactInfo,
    Attribute,
    AuthSet,
    Deployment,
    Device,
    DeviceStatus,
    InventoryDevice,
    NewDeployment,
)

try:
    __version__ = version("mender-sdk")
except PackageNotFoundError:  # pragma: no cover
    __version__ = "0.1.0"

__all__ = [
    "DEFAULT_SERVER_URL",
    "Artifact",
    "ArtifactInfo",
    "AsyncMender",
    "Attribute",
    "AuthSet",
    "AuthenticationError",
    "Deployment",
    "Device",
    "DeviceStatus",
    "InventoryDevice",
    "Mender",
    "MenderAPIError",
    "MenderError",
    "NewDeployment",
    "NotAuthenticatedError",
    "__version__",
]
