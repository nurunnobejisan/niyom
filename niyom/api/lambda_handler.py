"""AWS Lambda entry point (Mangum).

The SQLite artifact is bundled read-only inside the deployment package (see
infra/template.yaml). No secrets in the repo; configuration is environment
variables only.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from niyom.api.app import create_app


@lru_cache(maxsize=1)
def _handler():
    db_path = os.environ.get("NIYOM_DB", str(Path(__file__).resolve().parent / "niyom.db"))
    try:
        from mangum import Handler
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "Mangum is required for Lambda: pip install 'niyom[lambda]'"
        ) from exc
    return Handler(create_app(db_path), lifespan="off")


def handler(event, context):  # type: ignore[no-untyped-def]
    """AWS Lambda handler signature."""
    return _handler()(event, context)
