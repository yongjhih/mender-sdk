"""Unit tests for the synchronous Mender client and error handling."""

from __future__ import annotations

import base64

import httpx
import pytest
import respx

from mender import (
    DEFAULT_SERVER_URL,
    AuthenticationError,
    DeviceStatus,
    Mender,
    MenderAPIError,
    NewDeployment,
    NotAuthenticatedError,
)

BASE_URL = "https://mender.example.com"


def test_client_defaults_and_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MENDER_SERVER_URL", raising=False)
    monkeypatch.delenv("MENDER_TOKEN", raising=False)

    with Mender() as client:
        assert client.server_url == DEFAULT_SERVER_URL
        assert client.token is None

    monkeypatch.setenv("MENDER_SERVER_URL", "https://env.mender.local/")
    monkeypatch.setenv("MENDER_TOKEN", "env-jwt")

    with Mender() as client:
        assert client.server_url == "https://env.mender.local"
        assert client.token == "env-jwt"


@respx.mock
def test_custom_http_client_not_mutated_or_closed() -> None:
    respx.get(f"{BASE_URL}/api/management/v2/devauth/devices/count").mock(
        return_value=httpx.Response(200, json={"count": 3})
    )
    http = httpx.Client()
    with Mender(BASE_URL, token="tok", http_client=http) as client:
        assert client.count_devices() == 3
        assert not str(http.base_url)
        assert client.token == "tok"
    assert not http.is_closed
    http.close()


def test_unauthenticated_call_raises() -> None:
    with Mender(BASE_URL) as client, pytest.raises(NotAuthenticatedError):
        client.devices()


@respx.mock
def test_login_and_logout() -> None:
    login_route = respx.post(f"{BASE_URL}/api/management/v1/useradm/auth/login").mock(
        return_value=httpx.Response(200, text="  jwt-token-123\n")
    )
    logout_route = respx.post(f"{BASE_URL}/api/management/v1/useradm/auth/logout").mock(
        return_value=httpx.Response(204)
    )

    with Mender(BASE_URL) as client:
        token = client.login("alice@example.com", "s3cret")
        assert token == "jwt-token-123"
        assert client.token == "jwt-token-123"

        expected_basic = base64.b64encode(b"alice@example.com:s3cret").decode()
        assert login_route.calls[0].request.headers["Authorization"] == f"Basic {expected_basic}"

        client.logout()
        assert client.token is None
        assert logout_route.calls[0].request.headers["Authorization"] == "Bearer jwt-token-123"


@respx.mock
def test_devices_crud_and_auth_status() -> None:
    device_payload = {
        "id": "dev-1",
        "identity_data": {"mac": "aa:bb:cc:dd:ee:ff"},
        "status": "pending",
        "auth_sets": [
            {
                "id": "auth-1",
                "pubkey": "-----BEGIN PUBLIC KEY-----",
                "identity_data": {"mac": "aa:bb:cc:dd:ee:ff"},
                "status": "pending",
            }
        ],
    }

    respx.get(
        f"{BASE_URL}/api/management/v2/devauth/devices",
        params={"status": "pending", "page": "1", "per_page": "20"},
    ).mock(return_value=httpx.Response(200, json=[device_payload]))
    respx.get(f"{BASE_URL}/api/management/v2/devauth/devices/dev-1").mock(
        return_value=httpx.Response(200, json=device_payload)
    )
    respx.get(
        f"{BASE_URL}/api/management/v2/devauth/devices/count",
        params={"status": "accepted"},
    ).mock(return_value=httpx.Response(200, json={"count": 42}))
    accept_route = respx.put(
        f"{BASE_URL}/api/management/v2/devauth/devices/dev-1/auth/auth-1/status"
    ).mock(return_value=httpx.Response(204))
    decomm_route = respx.delete(f"{BASE_URL}/api/management/v2/devauth/devices/dev-1").mock(
        return_value=httpx.Response(204)
    )

    with Mender(BASE_URL, token="tok") as client:
        devs = client.devices(status=DeviceStatus.PENDING)
        assert len(devs) == 1
        assert devs[0].id == "dev-1"
        assert devs[0].status == DeviceStatus.PENDING

        single = client.device("dev-1")
        assert single.auth_sets[0].id == "auth-1"

        assert client.count_devices(status="accepted") == 42

        client.accept("dev-1", "auth-1")
        assert accept_route.calls[0].request.content == b'{"status":"accepted"}'

        client.reject("dev-1", "auth-1")
        assert accept_route.calls[1].request.content == b'{"status":"rejected"}'

        client.decommission("dev-1")
        assert decomm_route.called


@respx.mock
def test_iter_devices_link_header_pagination() -> None:
    next_link = f'<{BASE_URL}/api/management/v2/devauth/devices?page=2&per_page=2>; rel="next"'
    prev_link = f'<{BASE_URL}/api/management/v2/devauth/devices?page=1&per_page=2>; rel="prev"'
    respx.get(
        f"{BASE_URL}/api/management/v2/devauth/devices",
        params={"page": "1", "per_page": "2"},
    ).mock(
        return_value=httpx.Response(
            200,
            json=[{"id": "d1"}, {"id": "d2"}],
            headers={"Link": next_link},
        )
    )
    respx.get(
        f"{BASE_URL}/api/management/v2/devauth/devices",
        params={"page": "2", "per_page": "2"},
    ).mock(
        return_value=httpx.Response(
            200,
            json=[{"id": "d3"}, {"id": "d4"}],
            headers={"Link": prev_link},
        )
    )

    with Mender(BASE_URL, token="tok") as client:
        ids = [d.id for d in client.iter_devices(per_page=2)]
        assert ids == ["d1", "d2", "d3", "d4"]


@respx.mock
def test_iter_devices_fallback_pagination_without_link_header() -> None:
    respx.get(
        f"{BASE_URL}/api/management/v2/devauth/devices",
        params={"page": "1", "per_page": "2"},
    ).mock(return_value=httpx.Response(200, json=[{"id": "d1"}, {"id": "d2"}]))
    respx.get(
        f"{BASE_URL}/api/management/v2/devauth/devices",
        params={"page": "2", "per_page": "2"},
    ).mock(return_value=httpx.Response(200, json=[{"id": "d3"}]))

    with Mender(BASE_URL, token="tok") as client:
        ids = [d.id for d in client.iter_devices(per_page=2)]
        assert ids == ["d1", "d2", "d3"]


@respx.mock
def test_inventory_endpoints() -> None:
    inv_payload = {
        "id": "dev-1",
        "attributes": [
            {"name": "artifact_name", "value": "release-1.0", "scope": "inventory"},
            {"name": "device_type", "value": "raspberrypi4", "scope": "inventory"},
        ],
    }
    respx.get(
        f"{BASE_URL}/api/management/v1/inventory/devices",
        params={"page": "1", "per_page": "20"},
    ).mock(return_value=httpx.Response(200, json=[inv_payload]))
    respx.get(
        f"{BASE_URL}/api/management/v1/inventory/devices",
        params={"page": "1", "per_page": "100"},
    ).mock(return_value=httpx.Response(200, json=[inv_payload]))
    respx.get(f"{BASE_URL}/api/management/v1/inventory/devices/dev-1").mock(
        return_value=httpx.Response(200, json=inv_payload)
    )

    with Mender(BASE_URL, token="tok") as client:
        page = client.inventory()
        assert len(page) == 1
        assert page[0].attribute("artifact_name") == "release-1.0"

        all_inv = list(client.iter_inventory())
        assert [d.id for d in all_inv] == ["dev-1"]

        single = client.inventory_device("dev-1")
        assert single.attribute("device_type", scope="inventory") == "raspberrypi4"


@respx.mock
def test_deployments_and_artifacts() -> None:
    dep_payload = {
        "id": "dep-1",
        "name": "rollout-1",
        "artifact_name": "app-v2",
        "status": "inprogress",
        "device_count": 3,
    }
    respx.get(
        f"{BASE_URL}/api/management/v1/deployments/deployments",
        params={"status": "inprogress", "page": "1", "per_page": "20"},
    ).mock(return_value=httpx.Response(200, json=[dep_payload]))
    respx.get(
        f"{BASE_URL}/api/management/v1/deployments/deployments",
        params={"page": "1", "per_page": "100"},
    ).mock(return_value=httpx.Response(200, json=[dep_payload]))
    respx.get(f"{BASE_URL}/api/management/v1/deployments/deployments/dep-1").mock(
        return_value=httpx.Response(200, json=dep_payload)
    )
    create_route = respx.post(f"{BASE_URL}/api/management/v1/deployments/deployments").mock(
        return_value=httpx.Response(
            201, headers={"Location": "/api/management/v1/deployments/deployments/dep-99"}
        )
    )
    abort_route = respx.put(
        f"{BASE_URL}/api/management/v1/deployments/deployments/dep-99/status"
    ).mock(return_value=httpx.Response(204))
    respx.get(f"{BASE_URL}/api/management/v1/deployments/artifacts").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": "art-1",
                    "name": "app-v2",
                    "device_types_compatible": ["raspberrypi4"],
                    "info": {"format": "mender", "version": 3},
                    "signed": True,
                    "size": 1024,
                }
            ],
        )
    )

    with Mender(BASE_URL, token="tok") as client:
        assert client.deployments(status="inprogress")[0].id == "dep-1"
        assert [d.id for d in client.iter_deployments()] == ["dep-1"]
        assert client.deployment("dep-1").device_count == 3

        created_id = client.create_deployment(
            NewDeployment(name="rollout-2", artifact_name="app-v2", all_devices=True)
        )
        assert created_id == "dep-99"
        assert (
            create_route.calls[0].request.content
            == b'{"name":"rollout-2","artifact_name":"app-v2","all_devices":true}'
        )

        client.abort_deployment("dep-99")
        assert abort_route.calls[0].request.content == b'{"status":"aborted"}'

        arts = client.artifacts()
        assert len(arts) == 1
        assert arts[0].info is not None
        assert arts[0].info.version == 3


@respx.mock
def test_api_error_parsing() -> None:
    respx.get(f"{BASE_URL}/api/management/v2/devauth/devices/missing").mock(
        return_value=httpx.Response(
            404, json={"error": "device not found", "request_id": "req-abc"}
        )
    )
    respx.get(f"{BASE_URL}/api/management/v2/devauth/devices/unauthorized").mock(
        return_value=httpx.Response(401, json={"error": "invalid jwt"})
    )
    respx.get(f"{BASE_URL}/api/management/v2/devauth/devices/plain").mock(
        return_value=httpx.Response(
            502, text="bad gateway", headers={"X-Men-Requestid": "req-hdr"}
        )
    )

    with Mender(BASE_URL, token="tok") as client:
        with pytest.raises(MenderAPIError) as exc_404:
            client.device("missing")
        assert exc_404.value.status_code == 404
        assert exc_404.value.message == "device not found"
        assert exc_404.value.request_id == "req-abc"
        assert "req-abc" in str(exc_404.value)

        with pytest.raises(AuthenticationError) as exc_401:
            client.device("unauthorized")
        assert exc_401.value.status_code == 401
        assert exc_401.value.message == "invalid jwt"

        with pytest.raises(MenderAPIError) as exc_502:
            client.device("plain")
        assert exc_502.value.status_code == 502
        assert exc_502.value.message == "bad gateway"
        assert exc_502.value.request_id == "req-hdr"


@respx.mock
def test_path_encoding_and_edge_cases() -> None:
    respx.get(f"{BASE_URL}/api/management/v2/devauth/devices/dev%2F1").mock(
        return_value=httpx.Response(200, json={"id": "dev/1"})
    )
    respx.post(f"{BASE_URL}/api/management/v1/deployments/deployments").mock(
        return_value=httpx.Response(201)
    )
    respx.get(f"{BASE_URL}/api/management/v2/devauth/devices/null-req").mock(
        return_value=httpx.Response(
            500,
            json={"error": "boom", "request_id": None},
            headers={"X-Men-Requestid": "hdr-id"},
        )
    )

    with Mender(BASE_URL, token="tok") as client:
        assert client.device("dev/1").id == "dev/1"

        with pytest.raises(MenderAPIError, match="Location"):
            client.create_deployment(NewDeployment(name="r", artifact_name="a"))

        with pytest.raises(MenderAPIError) as exc_500:
            client.device("null-req")
        assert exc_500.value.request_id == "hdr-id"
