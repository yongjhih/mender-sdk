# Dev Container

This repository includes a VS Code / GitHub Codespaces [Dev Container](devcontainer.json) pre-configured with:

- **Python 3.12** & **[uv](https://docs.astral.sh/uv/)** (automatically runs `uv sync --dev` on container creation)
- **Node.js 22** (for running `covpages` locally when updating coverage reports)
- **VS Code extensions**: Python, Ruff (lint + format on save), Mypy, and Even Better TOML

## Quick Start

1. Open this folder in VS Code and run **Dev Containers: Reopen in Container** (or open in GitHub Codespaces).
2. Run tests, lint, and type-checking inside the container:

```bash
uv run pytest --cov=mender --cov-report=term-missing
uv run ruff check src tests
uv run mypy src tests
```
