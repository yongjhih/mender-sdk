"""Unit tests for the asynchronous AsyncMender client."""

from __future__ import annotations

import httpx
import pytest
import respx

from mender import (
    AsyncMender,
    AuthenticationError,
    DeviceStatus,
    NewDeployment,
    NotAuthenticatedError,
)

BASE_URL = "https://mender.example.com"


async def test_async_custom_http_client_and_unauthenticated() -> None:
    http = httpx.AsyncClient()
    async with AsyncMender(BASE_URL, http_client=http) as client:
        assert not str(http.base_url)
        with pytest.raises(NotAuthenticatedError):
            await client.devices()
    assert not http.is_closed
    await http.aclose()


@respx.mock
async def test_async_login_logout_and_401() -> None:
    respx.post(f"{BASE_URL}/api/management/v1/useradm/auth/login").mock(
        return_value=httpx.Response(200, text="async-jwt")
    )
    respx.post(f"{BASE_URL}/api/management/v1/useradm/auth/logout").mock(
        return_value=httpx.Response(204)
    )
    respx.get(f"{BASE_URL}/api/management/v2/devauth/devices/bad").mock(
        return_value=httpx.Response(401, json={"error": "expired"})
    )

    async with AsyncMender(BASE_URL) as client:
        assert await client.login("bob@example.com", "pw") == "async-jwt"
        with pytest.raises(AuthenticationError):
            await client.device("bad")
        await client.logout()
        assert client.token is None


@respx.mock
async def test_async_devices_inventory_deployments_artifacts() -> None:
    next_link = f'<{BASE_URL}/api/management/v2/devauth/devices?page=2&per_page=1>; rel="next"'
    respx.get(
        f"{BASE_URL}/api/management/v2/devauth/devices",
        params={"page": "1", "per_page": "1"},
    ).mock(
        return_value=httpx.Response(
            200,
            json=[{"id": "d1", "status": "accepted"}],
            headers={"Link": next_link},
        )
    )
    respx.get(
        f"{BASE_URL}/api/management/v2/devauth/devices",
        params={"page": "2", "per_page": "1"},
    ).mock(return_value=httpx.Response(200, json=[]))
    respx.get(
        f"{BASE_URL}/api/management/v2/devauth/devices",
        params={"page": "1", "per_page": "20"},
    ).mock(return_value=httpx.Response(200, json=[{"id": "d1", "status": "accepted"}]))
    respx.get(f"{BASE_URL}/api/management/v2/devauth/devices/d1").mock(
        return_value=httpx.Response(200, json={"id": "d1", "status": "accepted"})
    )
    respx.get(f"{BASE_URL}/api/management/v2/devauth/devices/count").mock(
        return_value=httpx.Response(200, json={"count": 7})
    )
    respx.put(f"{BASE_URL}/api/management/v2/devauth/devices/d1/auth/a1/status").mock(
        return_value=httpx.Response(204)
    )
    respx.delete(f"{BASE_URL}/api/management/v2/devauth/devices/d1").mock(
        return_value=httpx.Response(204)
    )
    respx.get(
        f"{BASE_URL}/api/management/v1/inventory/devices",
        params={"page": "1", "per_page": "20"},
    ).mock(return_value=httpx.Response(200, json=[{"id": "d1", "attributes": []}]))
    respx.get(
        f"{BASE_URL}/api/management/v1/inventory/devices",
        params={"page": "1", "per_page": "100"},
    ).mock(return_value=httpx.Response(200, json=[{"id": "d1", "attributes": []}]))
    respx.get(f"{BASE_URL}/api/management/v1/inventory/devices/d1").mock(
        return_value=httpx.Response(200, json={"id": "d1", "attributes": []})
    )
    respx.get(
        f"{BASE_URL}/api/management/v1/deployments/deployments",
        params={"page": "1", "per_page": "20"},
    ).mock(
        return_value=httpx.Response(
            200, json=[{"id": "dep-1", "name": "rel", "artifact_name": "a1"}]
        )
    )
    respx.get(
        f"{BASE_URL}/api/management/v1/deployments/deployments",
        params={"page": "1", "per_page": "100"},
    ).mock(
        return_value=httpx.Response(
            200, json=[{"id": "dep-1", "name": "rel", "artifact_name": "a1"}]
        )
    )
    respx.get(f"{BASE_URL}/api/management/v1/deployments/deployments/dep-1").mock(
        return_value=httpx.Response(
            200, json={"id": "dep-1", "name": "rel", "artifact_name": "a1"}
        )
    )
    respx.post(f"{BASE_URL}/api/management/v1/deployments/deployments").mock(
        return_value=httpx.Response(201, headers={"Location": "/deployments/dep-2"})
    )
    respx.put(f"{BASE_URL}/api/management/v1/deployments/deployments/dep-2/status").mock(
        return_value=httpx.Response(204)
    )
    respx.get(f"{BASE_URL}/api/management/v1/deployments/artifacts").mock(
        return_value=httpx.Response(200, json=[{"id": "art-1", "name": "a1"}])
    )

    async with AsyncMender(BASE_URL, token="tok") as client:
        assert (await client.devices())[0].status == DeviceStatus.ACCEPTED
        assert [d.id async for d in client.iter_devices(per_page=1)] == ["d1"]
        assert (await client.device("d1")).id == "d1"
        assert await client.count_devices() == 7

        await client.accept("d1", "a1")
        await client.reject("d1", "a1")
        await client.decommission("d1")

        assert len(await client.inventory()) == 1
        assert [d.id async for d in client.iter_inventory()] == ["d1"]
        assert (await client.inventory_device("d1")).id == "d1"

        assert len(await client.deployments()) == 1
        assert [d.id async for d in client.iter_deployments()] == ["dep-1"]
        assert (await client.deployment("dep-1")).artifact_name == "a1"
        assert (
            await client.create_deployment(NewDeployment(name="r", artifact_name="a1"))
            == "dep-2"
        )
        await client.abort_deployment("dep-2")
        assert (await client.artifacts())[0].id == "art-1"
