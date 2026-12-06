"""Unit tests for the mender-sdk CLI."""

from __future__ import annotations

import json

import httpx
import pytest
import respx

from mender.cli import _dump, main
from mender.models import Device

BASE_URL = "https://mender.example.com"


def test_dump_helper() -> None:
    assert json.loads(_dump(Device(id="d1")))["id"] == "d1"
    assert json.loads(_dump([Device(id="d1"), {"raw": 1}]))[1] == {"raw": 1}
    assert json.loads(_dump({"ok": True})) == {"ok": True}


@respx.mock
def test_cli_login_and_prompt(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    respx.post(f"{BASE_URL}/api/management/v1/useradm/auth/login").mock(
        return_value=httpx.Response(200, text="tok-xyz")
    )

    assert main(["--server", BASE_URL, "login", "-u", "me@example.com", "-p", "pw"]) == 0
    assert capsys.readouterr().out.strip() == "tok-xyz"

    monkeypatch.setattr("getpass.getpass", lambda _prompt: "prompted-pw")
    assert main(["--server", BASE_URL, "login", "-u", "me@example.com"]) == 0
    assert capsys.readouterr().out.strip() == "tok-xyz"


@respx.mock
def test_cli_commands(capsys: pytest.CaptureFixture[str]) -> None:
    respx.get(
        f"{BASE_URL}/api/management/v2/devauth/devices",
        params={"page": "1", "per_page": "20"},
    ).mock(return_value=httpx.Response(200, json=[{"id": "d1"}]))
    respx.get(f"{BASE_URL}/api/management/v2/devauth/devices/count").mock(
        return_value=httpx.Response(200, json={"count": 5})
    )
    respx.get(
        f"{BASE_URL}/api/management/v1/inventory/devices",
        params={"page": "1", "per_page": "20"},
    ).mock(return_value=httpx.Response(200, json=[{"id": "d1", "attributes": []}]))
    respx.get(
        f"{BASE_URL}/api/management/v1/deployments/deployments",
        params={"page": "1", "per_page": "20"},
    ).mock(
        return_value=httpx.Response(
            200, json=[{"id": "dep-1", "name": "r1", "artifact_name": "a1"}]
        )
    )
    respx.get(f"{BASE_URL}/api/management/v1/deployments/artifacts").mock(
        return_value=httpx.Response(200, json=[{"id": "art-1", "name": "a1"}])
    )

    assert main(["--server", BASE_URL, "--token", "t", "devices"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["id"] == "d1"

    assert main(["--server", BASE_URL, "--token", "t", "devices", "--all"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["id"] == "d1"

    assert main(["--server", BASE_URL, "--token", "t", "count"]) == 0
    assert capsys.readouterr().out.strip() == "5"

    assert main(["--server", BASE_URL, "--token", "t", "inventory"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["id"] == "d1"

    assert main(["--server", BASE_URL, "--token", "t", "inventory", "--all"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["id"] == "d1"

    assert main(["--server", BASE_URL, "--token", "t", "deployments"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["id"] == "dep-1"

    assert main(["--server", BASE_URL, "--token", "t", "artifacts"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["id"] == "art-1"


def test_cli_error_returns_nonzero(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MENDER_TOKEN", raising=False)
    code = main(["--server", BASE_URL, "devices"])
    assert code == 1
    assert "error:" in capsys.readouterr().err


@respx.mock
def test_cli_network_error_returns_nonzero(capsys: pytest.CaptureFixture[str]) -> None:
    respx.get(f"{BASE_URL}/api/management/v2/devauth/devices/count").mock(
        side_effect=httpx.ConnectError("connection refused")
    )
    code = main(["--server", BASE_URL, "--token", "t", "count"])
    assert code == 1
    assert "connection refused" in capsys.readouterr().err
