"""Minimal CLI for inspecting and managing a Mender server."""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from collections.abc import Sequence
from typing import Any

import httpx

from mender import __version__
from mender.client import DEFAULT_SERVER_URL, Mender
from mender.errors import MenderError


def _dump(data: Any) -> str:
    if isinstance(data, list):
        serialized = [
            item.model_dump(mode="json") if hasattr(item, "model_dump") else item for item in data
        ]
    elif hasattr(data, "model_dump"):
        serialized = data.model_dump(mode="json")
    else:
        serialized = data
    return json.dumps(serialized, indent=2)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mender-sdk",
        description="CLI for the Mender Management API.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--server",
        default=None,
        help=f"Mender server URL (default: $MENDER_SERVER_URL or {DEFAULT_SERVER_URL})",
    )
    parser.add_argument(
        "--token",
        default=None,
        help="Personal access token or JWT (default: $MENDER_TOKEN)",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    p_login = sub.add_parser("login", help="Authenticate and print a JWT to stdout")
    p_login.add_argument("--username", "-u", required=True, help="Account email / username")
    p_login.add_argument(
        "--password",
        "-p",
        default=None,
        help="Account password (prompts securely if omitted)",
    )

    p_devices = sub.add_parser("devices", help="List devices from device-auth")
    p_devices.add_argument("--status", default=None, help="Filter by device status")
    p_devices.add_argument("--page", type=int, default=1)
    p_devices.add_argument("--per-page", type=int, default=20)
    p_devices.add_argument("--all", action="store_true", help="Fetch all pages")

    p_count = sub.add_parser("count", help="Count devices in device-auth")
    p_count.add_argument("--status", default=None, help="Filter by device status")

    p_inv = sub.add_parser("inventory", help="List inventory devices")
    p_inv.add_argument("--page", type=int, default=1)
    p_inv.add_argument("--per-page", type=int, default=20)
    p_inv.add_argument("--all", action="store_true", help="Fetch all pages")

    p_dep = sub.add_parser("deployments", help="List deployments")
    p_dep.add_argument("--status", default=None, help="Filter by deployment status")
    p_dep.add_argument("--page", type=int, default=1)
    p_dep.add_argument("--per-page", type=int, default=20)

    sub.add_parser("artifacts", help="List uploaded artifacts")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        with Mender(server_url=args.server, token=args.token) as client:
            if args.command == "login":
                password = (
                    args.password
                    if args.password is not None
                    else getpass.getpass("Mender password: ")
                )
                print(client.login(args.username, password))
            elif args.command == "devices":
                if args.all:
                    result = list(client.iter_devices(status=args.status, per_page=args.per_page))
                else:
                    result = client.devices(
                        status=args.status, page=args.page, per_page=args.per_page
                    )
                print(_dump(result))
            elif args.command == "count":
                print(client.count_devices(status=args.status))
            elif args.command == "inventory":
                if args.all:
                    inv = list(client.iter_inventory(per_page=args.per_page))
                else:
                    inv = client.inventory(page=args.page, per_page=args.per_page)
                print(_dump(inv))
            elif args.command == "deployments":
                deps = client.deployments(
                    status=args.status, page=args.page, per_page=args.per_page
                )
                print(_dump(deps))
            elif args.command == "artifacts":
                print(_dump(client.artifacts()))
    except (MenderError, httpx.HTTPError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
