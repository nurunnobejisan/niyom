# Contributing to Niyom

Contributions are welcome! Check our [open `good first issue` list](https://github.com/nurunnobejisan/niyom/labels/good%20first%20issue) to get started (e.g. verifying extracted relations, adding topic keywords, improving Bangla/English regex patterns, or adding OCR fixtures).

## Local Development Setup

```bash
git clone https://github.com/nurunnobejisan/niyom.git
cd niyom
uv venv --python 3.12 .venv
uv pip install -e ".[dev,mcp]"
```

Run lint, type checking, and offline tests before opening a PR:

```bash
uv run ruff check niyom tests
uv run mypy niyom
uv run pytest --cov=niyom --cov-fail-under=85
```

## PR Guidelines

1. Never commit raw PDFs, `.db` binaries, or secrets (`.env`, API keys).
2. Keep every answer/extraction traceable to public Bangladesh Bank / BFIU source URLs.
3. Add unit tests under `tests/` for any new parser, relation rule, API route, or MCP tool.

See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) and [DATA_STATEMENT.md](DATA_STATEMENT.md).
