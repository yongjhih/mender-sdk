"""Synchronous and asynchronous clients for the Mender Management API.

Both clients share the same endpoint definitions (:class:`_Call` builders below),
so the sync and async surfaces can never drift apart.
"""

from __future__ import annotations

import functools
import os
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass, field
from types import TracebackType
from typing import Any, Generic, TypeVar
from urllib.parse import quote

import httpx
from pydantic import TypeAdapter

from mender.errors import MenderAPIError, NotAuthenticatedError
from mender.models import (
    Artifact,
    Deployment,
    Device,
    DeviceStatus,
    InventoryDevice,
    NewDeployment,
)

__all__ = ["DEFAULT_SERVER_URL", "AsyncMender", "Mender"]

DEFAULT_SERVER_URL = "https://hosted.mender.io"
DEFAULT_TIMEOUT = 30.0
DEFAULT_PER_PAGE = 20

_USERADM = "/api/management/v1/useradm"
_DEVAUTH = "/api/management/v2/devauth"
_INVENTORY = "/api/management/v1/inventory"
_DEPLOYMENTS = "/api/management/v1/deployments"

T = TypeVar("T")
SelfT = TypeVar("SelfT", bound="_BaseClient[Any]")
ClientT = TypeVar("ClientT", httpx.Client, httpx.AsyncClient)


def _none(_: httpx.Response) -> None:
    return None


@functools.cache
def _parse_list(model: type[T]) -> Callable[[httpx.Response], list[T]]:
    adapter = TypeAdapter(list[model])  # type: ignore[valid-type]

    def parse(response: httpx.Response) -> list[T]:
        return adapter.validate_python(response.json())

    return parse


@functools.cache
def _parse_one(model: type[T]) -> Callable[[httpx.Response], T]:
    adapter = TypeAdapter(model)

    def parse(response: httpx.Response) -> T:
        return adapter.validate_python(response.json())

    return parse


def _parse_count(response: httpx.Response) -> int:
    return int(response.json()["count"])


def _parse_location_id(response: httpx.Response) -> str:
    location = str(response.headers.get("Location", "")).rstrip("/")
    resource_id = location.rsplit("/", 1)[-1]
    if not resource_id:
        raise MenderAPIError(
            response.status_code,
            "Server response missing Location header with resource id",
            response=response,
        )
    return resource_id


def _seg(value: str) -> str:
    return quote(value, safe="")


def _status_value(status: DeviceStatus | str | None) -> str | None:
    if status is None:
        return None
    return status.value if isinstance(status, DeviceStatus) else status


def _drop_none(params: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in params.items() if v is not None}


@dataclass(frozen=True)
class _Call(Generic[T]):
    """A fully described API call: what to send and how to read the answer."""

    method: str
    path: str
    parse: Callable[[httpx.Response], T]
    params: dict[str, Any] = field(default_factory=dict)
    json: Any = None
    auth: httpx.Auth | None = None
    authenticated: bool = True


class _Endpoints:
    """Pure builders for every supported endpoint. No I/O happens here."""

    @staticmethod
    def login(username: str, password: str) -> _Call[str]:
        return _Call(
            "POST",
            f"{_USERADM}/auth/login",
            parse=lambda r: r.text.strip(),
            auth=httpx.BasicAuth(username, password),
            authenticated=False,
        )

    @staticmethod
    def logout() -> _Call[None]:
        return _Call("POST", f"{_USERADM}/auth/logout", parse=_none)

    @staticmethod
    def devices(
        *, status: DeviceStatus | str | None, page: int, per_page: int
    ) -> _Call[list[Device]]:
        params = _drop_none(
            {"status": _status_value(status), "page": page, "per_page": per_page}
        )
        return _Call("GET", f"{_DEVAUTH}/devices", parse=_parse_list(Device), params=params)

    @staticmethod
    def device(device_id: str) -> _Call[Device]:
        return _Call("GET", f"{_DEVAUTH}/devices/{_seg(device_id)}", parse=_parse_one(Device))

    @staticmethod
    def count_devices(status: DeviceStatus | str | None) -> _Call[int]:
        params = _drop_none({"status": _status_value(status)})
        return _Call("GET", f"{_DEVAUTH}/devices/count", parse=_parse_count, params=params)

    @staticmethod
    def set_auth_status(
        device_id: str, auth_set_id: str, status: DeviceStatus | str
    ) -> _Call[None]:
        return _Call(
            "PUT",
            f"{_DEVAUTH}/devices/{_seg(device_id)}/auth/{_seg(auth_set_id)}/status",
            parse=_none,
            json={"status": _status_value(status)},
        )

    @staticmethod
    def decommission(device_id: str) -> _Call[None]:
        return _Call("DELETE", f"{_DEVAUTH}/devices/{_seg(device_id)}", parse=_none)

    @staticmethod
    def inventory(*, page: int, per_page: int) -> _Call[list[InventoryDevice]]:
        return _Call(
            "GET",
            f"{_INVENTORY}/devices",
            parse=_parse_list(InventoryDevice),
            params={"page": page, "per_page": per_page},
        )

    @staticmethod
    def inventory_device(device_id: str) -> _Call[InventoryDevice]:
        return _Call(
            "GET",
            f"{_INVENTORY}/devices/{_seg(device_id)}",
            parse=_parse_one(InventoryDevice),
        )

    @staticmethod
    def deployments(
        *, status: str | None, page: int, per_page: int
    ) -> _Call[list[Deployment]]:
        params = _drop_none({"status": status, "page": page, "per_page": per_page})
        return _Call(
            "GET",
            f"{_DEPLOYMENTS}/deployments",
            parse=_parse_list(Deployment),
            params=params,
        )

    @staticmethod
    def deployment(deployment_id: str) -> _Call[Deployment]:
        return _Call(
            "GET",
            f"{_DEPLOYMENTS}/deployments/{_seg(deployment_id)}",
            parse=_parse_one(Deployment),
        )

    @staticmethod
    def create_deployment(body: NewDeployment) -> _Call[str]:
        return _Call(
            "POST",
            f"{_DEPLOYMENTS}/deployments",
            parse=_parse_location_id,
            json=body.model_dump(exclude_none=True),
        )

    @staticmethod
    def abort_deployment(deployment_id: str) -> _Call[None]:
        return _Call(
            "PUT",
            f"{_DEPLOYMENTS}/deployments/{_seg(deployment_id)}/status",
            parse=_none,
            json={"status": "aborted"},
        )

    @staticmethod
    def artifacts() -> _Call[list[Artifact]]:
        return _Call("GET", f"{_DEPLOYMENTS}/artifacts", parse=_parse_list(Artifact))


def _has_next_page(response: httpx.Response, items: int, per_page: int) -> bool:
    if "next" in response.links:
        return True
    if response.headers.get("Link") is not None:
        return False  # server paginates via Link and there is no "next"
    return items >= per_page


class _BaseClient(Generic[ClientT]):
    _http: ClientT

    def __init__(
        self,
        server_url: str | None = None,
        *,
        token: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.server_url = (
            server_url or os.environ.get("MENDER_SERVER_URL") or DEFAULT_SERVER_URL
        ).rstrip("/")
        self.token: str | None = token or os.environ.get("MENDER_TOKEN") or None
        self.timeout = timeout

    def _request(self, call: _Call[Any]) -> httpx.Request:
        headers = {"Accept": "application/json"}
        if call.authenticated:
            if not self.token:
                raise NotAuthenticatedError(
                    "No token: call login() first or pass token= / set MENDER_TOKEN"
                )
            headers["Authorization"] = f"Bearer {self.token}"
        url = call.path if str(self._http.base_url) else f"{self.server_url}{call.path}"
        request = self._http.build_request(
            call.method,
            url,
            params=call.params or None,
            json=call.json,
            headers=headers,
        )
        if call.auth is not None:
            request = next(call.auth.auth_flow(request))
        return request

    @staticmethod
    def _check(response: httpx.Response) -> None:
        if response.is_error:
            raise MenderAPIError.from_response(response)


class Mender(_BaseClient[httpx.Client]):
    """Blocking client for the Mender Management API.

    >>> with Mender("https://hosted.mender.io") as mender:  # doctest: +SKIP
    ...     mender.login("me@example.com", "secret")
    ...     for device in mender.iter_devices(status="accepted"):
    ...         print(device.id)

    ``server_url`` and ``token`` default to the ``MENDER_SERVER_URL`` and
    ``MENDER_TOKEN`` environment variables. Pass ``http_client`` to supply your own
    configured :class:`httpx.Client` (proxies, custom CA, transports for tests…).
    """

    def __init__(
        self,
        server_url: str | None = None,
        *,
        token: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        http_client: httpx.Client | None = None,
    ) -> None:
        super().__init__(server_url, token=token, timeout=timeout)
        self._owns_http = http_client is None
        self._http = http_client or httpx.Client(base_url=self.server_url, timeout=timeout)

    def __enter__(self) -> Mender:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        if self._owns_http:
            self._http.close()

    def _send_raw(self, call: _Call[Any]) -> httpx.Response:
        response = self._http.send(self._request(call))
        self._check(response)
        return response

    def _send(self, call: _Call[T]) -> T:
        return call.parse(self._send_raw(call))

    def _paginate(self, build: Callable[[int], _Call[list[T]]], per_page: int) -> Iterator[T]:
        page = 1
        while True:
            call = build(page)
            response = self._send_raw(call)
            items = call.parse(response)
            yield from items
            if not items or not _has_next_page(response, len(items), per_page):
                return
            page += 1

    # -- auth ---------------------------------------------------------------
    def login(self, username: str, password: str) -> str:
        """Exchange credentials for a JWT, store it on the client and return it."""
        self.token = self._send(_Endpoints.login(username, password))
        return self.token

    def logout(self) -> None:
        """Invalidate the current token on the server and forget it locally."""
        self._send(_Endpoints.logout())
        self.token = None

    # -- device auth ----------------------------------------------------------
    def devices(
        self,
        *,
        status: DeviceStatus | str | None = None,
        page: int = 1,
        per_page: int = DEFAULT_PER_PAGE,
    ) -> list[Device]:
        """Return one page of devices."""
        return self._send(_Endpoints.devices(status=status, page=page, per_page=per_page))

    def iter_devices(
        self, *, status: DeviceStatus | str | None = None, per_page: int = 100
    ) -> Iterator[Device]:
        """Iterate over every device, transparently following pages."""
        return self._paginate(
            lambda p: _Endpoints.devices(status=status, page=p, per_page=per_page), per_page
        )

    def device(self, device_id: str) -> Device:
        return self._send(_Endpoints.device(device_id))

    def count_devices(self, *, status: DeviceStatus | str | None = None) -> int:
        return self._send(_Endpoints.count_devices(status))

    def set_auth_status(
        self, device_id: str, auth_set_id: str, status: DeviceStatus | str
    ) -> None:
        self._send(_Endpoints.set_auth_status(device_id, auth_set_id, status))

    def accept(self, device_id: str, auth_set_id: str) -> None:
        self.set_auth_status(device_id, auth_set_id, DeviceStatus.ACCEPTED)

    def reject(self, device_id: str, auth_set_id: str) -> None:
        self.set_auth_status(device_id, auth_set_id, DeviceStatus.REJECTED)

    def decommission(self, device_id: str) -> None:
        self._send(_Endpoints.decommission(device_id))

    # -- inventory --------------------------------------------------------------
    def inventory(
        self, *, page: int = 1, per_page: int = DEFAULT_PER_PAGE
    ) -> list[InventoryDevice]:
        return self._send(_Endpoints.inventory(page=page, per_page=per_page))

    def iter_inventory(self, *, per_page: int = 100) -> Iterator[InventoryDevice]:
        return self._paginate(lambda p: _Endpoints.inventory(page=p, per_page=per_page), per_page)

    def inventory_device(self, device_id: str) -> InventoryDevice:
        return self._send(_Endpoints.inventory_device(device_id))

    # -- deployments ------------------------------------------------------------
    def deployments(
        self, *, status: str | None = None, page: int = 1, per_page: int = DEFAULT_PER_PAGE
    ) -> list[Deployment]:
        return self._send(_Endpoints.deployments(status=status, page=page, per_page=per_page))

    def iter_deployments(
        self, *, status: str | None = None, per_page: int = 100
    ) -> Iterator[Deployment]:
        return self._paginate(
            lambda p: _Endpoints.deployments(status=status, page=p, per_page=per_page), per_page
        )

    def deployment(self, deployment_id: str) -> Deployment:
        return self._send(_Endpoints.deployment(deployment_id))

    def create_deployment(self, deployment: NewDeployment) -> str:
        """Create a deployment and return its id."""
        return self._send(_Endpoints.create_deployment(deployment))

    def abort_deployment(self, deployment_id: str) -> None:
        self._send(_Endpoints.abort_deployment(deployment_id))

    def artifacts(self) -> list[Artifact]:
        return self._send(_Endpoints.artifacts())


class AsyncMender(_BaseClient[httpx.AsyncClient]):
    """Asyncio client for the Mender Management API. Mirrors :class:`Mender`.

    >>> async with AsyncMender() as mender:  # doctest: +SKIP
    ...     await mender.login("me@example.com", "secret")
    ...     async for device in mender.iter_devices():
    ...         print(device.id)
    """

    def __init__(
        self,
        server_url: str | None = None,
        *,
        token: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        super().__init__(server_url, token=token, timeout=timeout)
        self._owns_http = http_client is None
        self._http = http_client or httpx.AsyncClient(base_url=self.server_url, timeout=timeout)

    async def __aenter__(self) -> AsyncMender:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_http:
            await self._http.aclose()

    async def _send_raw(self, call: _Call[Any]) -> httpx.Response:
        response = await self._http.send(self._request(call))
        self._check(response)
        return response

    async def _send(self, call: _Call[T]) -> T:
        return call.parse(await self._send_raw(call))

    async def _paginate(
        self, build: Callable[[int], _Call[list[T]]], per_page: int
    ) -> AsyncIterator[T]:
        page = 1
        while True:
            call = build(page)
            response = await self._send_raw(call)
            items = call.parse(response)
            for item in items:
                yield item
            if not items or not _has_next_page(response, len(items), per_page):
                return
            page += 1

    # -- auth ---------------------------------------------------------------
    async def login(self, username: str, password: str) -> str:
        self.token = await self._send(_Endpoints.login(username, password))
        return self.token

    async def logout(self) -> None:
        await self._send(_Endpoints.logout())
        self.token = None

    # -- device auth ----------------------------------------------------------
    async def devices(
        self,
        *,
        status: DeviceStatus | str | None = None,
        page: int = 1,
        per_page: int = DEFAULT_PER_PAGE,
    ) -> list[Device]:
        return await self._send(_Endpoints.devices(status=status, page=page, per_page=per_page))

    def iter_devices(
        self, *, status: DeviceStatus | str | None = None, per_page: int = 100
    ) -> AsyncIterator[Device]:
        return self._paginate(
            lambda p: _Endpoints.devices(status=status, page=p, per_page=per_page), per_page
        )

    async def device(self, device_id: str) -> Device:
        return await self._send(_Endpoints.device(device_id))

    async def count_devices(self, *, status: DeviceStatus | str | None = None) -> int:
        return await self._send(_Endpoints.count_devices(status))

    async def set_auth_status(
        self, device_id: str, auth_set_id: str, status: DeviceStatus | str
    ) -> None:
        await self._send(_Endpoints.set_auth_status(device_id, auth_set_id, status))

    async def accept(self, device_id: str, auth_set_id: str) -> None:
        await self.set_auth_status(device_id, auth_set_id, DeviceStatus.ACCEPTED)

    async def reject(self, device_id: str, auth_set_id: str) -> None:
        await self.set_auth_status(device_id, auth_set_id, DeviceStatus.REJECTED)

    async def decommission(self, device_id: str) -> None:
        await self._send(_Endpoints.decommission(device_id))

    # -- inventory --------------------------------------------------------------
    async def inventory(
        self, *, page: int = 1, per_page: int = DEFAULT_PER_PAGE
    ) -> list[InventoryDevice]:
        return await self._send(_Endpoints.inventory(page=page, per_page=per_page))

    def iter_inventory(self, *, per_page: int = 100) -> AsyncIterator[InventoryDevice]:
        return self._paginate(lambda p: _Endpoints.inventory(page=p, per_page=per_page), per_page)

    async def inventory_device(self, device_id: str) -> InventoryDevice:
        return await self._send(_Endpoints.inventory_device(device_id))

    # -- deployments ------------------------------------------------------------
    async def deployments(
        self, *, status: str | None = None, page: int = 1, per_page: int = DEFAULT_PER_PAGE
    ) -> list[Deployment]:
        return await self._send(
            _Endpoints.deployments(status=status, page=page, per_page=per_page)
        )

    def iter_deployments(
        self, *, status: str | None = None, per_page: int = 100
    ) -> AsyncIterator[Deployment]:
        return self._paginate(
            lambda p: _Endpoints.deployments(status=status, page=p, per_page=per_page), per_page
        )

    async def deployment(self, deployment_id: str) -> Deployment:
        return await self._send(_Endpoints.deployment(deployment_id))

    async def create_deployment(self, deployment: NewDeployment) -> str:
        return await self._send(_Endpoints.create_deployment(deployment))

    async def abort_deployment(self, deployment_id: str) -> None:
        await self._send(_Endpoints.abort_deployment(deployment_id))

    async def artifacts(self) -> list[Artifact]:
        return await self._send(_Endpoints.artifacts())
