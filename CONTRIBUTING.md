# Contributing to Niyom

Contributions welcome. Please open an issue first. Add topic keywords, verify
relations, improve regex patterns.

## Development

```bash
uv venv --python 3.12 .venv
uv pip install -e ".[dev]"
uv run pytest --cov=niyom --cov-fail-under=85
uv run ruff check niyom tests
uv run mypy niyom
```

Notes:

- Tests are offline; network-touching tests are marked.
- OCR and embedding tests require optional extras (`[ocr]`, `[embeddings]`).
- Keep honesty claims accurate: say "not measured yet" for anything without
  evidence.
