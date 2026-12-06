# mender-sdk

[![Coverage](https://yongjhih.github.io/mender-sdk/covpages/badge.svg)](https://yongjhih.github.io/mender-sdk/covpages/)
[![Docs](https://img.shields.io/badge/docs-github%20pages-0f172a.svg)](https://yongjhih.github.io/mender-sdk/)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab.svg)](https://www.python.org/)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)
[![Devcontainer](https://img.shields.io/badge/devcontainer-ready-blue.svg)](.devcontainer/devcontainer.json)
[![Docker Wrapper](https://img.shields.io/badge/docker-wrapper-informational.svg)](bin/mender-sdk-docker)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

Typed Python SDK (**sync + async**) and CLI for the [Mender Management API](https://docs.mender.io/api/) — built on `httpx` and `pydantic` v2, managed with `uv`.

- **Documentation**: https://yongjhih.github.io/mender-sdk/
- **Coverage Report (`covpages`)**: https://yongjhih.github.io/mender-sdk/covpages/

## Installation

```bash
uv add git+https://github.com/yongjhih/mender-sdk.git
# or with pip
pip install git+https://github.com/yongjhih/mender-sdk.git
```

## Quick Start

### Synchronous

```python
from mender import DeviceStatus, Mender, NewDeployment

with Mender("https://hosted.mender.io") as client:
    client.login("me@example.com", "secret")

    # Iterate transparently across paginated device lists
    for device in client.iter_devices(status=DeviceStatus.ACCEPTED):
        print(device.id, device.identity_data)

    # Create a deployment
    deployment_id = client.create_deployment(
        NewDeployment(
            name="release-2026.12",
            artifact_name="app-v2.1.0",
            all_devices=True,
        )
    )
```

### Asynchronous

```python
import asyncio
from mender import AsyncMender

async def main() -> None:
    async with AsyncMender(token="your-jwt-or-pat") as client:
        total = await client.count_devices(status="accepted")
        print(f"Accepted devices: {total}")

        async for inv in client.iter_inventory():
            print(inv.id, inv.attribute("artifact_name"))

asyncio.run(main())
```

### Environment Variables

`MENDER_SERVER_URL` (defaults to `https://hosted.mender.io`) and `MENDER_TOKEN` are read automatically by both `Mender` and `AsyncMender` as well as the `mender-sdk` CLI.

### CLI & Docker Wrapper

```bash
# Local CLI via uv
uv run mender-sdk --server https://hosted.mender.io devices --status accepted

# Zero-install container wrapper (supports docker or podman)
./bin/mender-sdk-docker build
MENDER_TOKEN="..." ./bin/mender-sdk-docker devices --all
```

## Development

```bash
# Install dependencies (creates .venv and uv.lock)
uv sync

# Run tests with branch coverage and LCOV output
uv run pytest --cov=mender --cov-report=term-missing --cov-report=lcov:coverage/lcov.info

# Static analysis & linting
uv run ruff check src tests
uv run mypy src tests
```

### Dev Container

Open this repository in VS Code or GitHub Codespaces — `.devcontainer/devcontainer.json` installs Python 3.12, `uv`, Ruff, and Mypy extensions automatically and runs `uv sync` on creation.

## License

[MIT](LICENSE)
