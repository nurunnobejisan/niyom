# Contributing to Niyom

Contributions welcome. Please open an issue first. Add topic keywords, verify relations, improve regex patterns.

## Development

```bash
pip install -e ".[dev]"
pytest --cov=niyom
ruff check niyom tests
mypy niyom
```
