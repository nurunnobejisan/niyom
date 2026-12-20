"""Shared configuration: paths, crawl politeness policy, contact identity.

Set ``NIYOM_CONTACT_EMAIL`` to a monitored address before running large crawls.
When it is unset the crawler advertises the project issue tracker instead.
"""

from __future__ import annotations

import os
from pathlib import Path

# --- Identity ---------------------------------------------------------------
CONTACT_EMAIL = os.environ.get("NIYOM_CONTACT_EMAIL", "").strip()
CONTACT_URL = (
    f"mailto:{CONTACT_EMAIL}"
    if CONTACT_EMAIL
    else "https://github.com/nurunnobejisan/niyom/issues"
)
USER_AGENT = (
    f"NiyomBot/0.5 (+https://github.com/nurunnobejisan/niyom; contact: {CONTACT_URL}) "
    "bulk-metadata-research"
)

# --- Politeness policy (see DATA_STATEMENT.md) ------------------------------
MIN_REQUEST_INTERVAL_S = 3.0  # never faster than 1 request / 3 s
REQUEST_TIMEOUT_S = 30.0
MAX_RETRIES = 3

# --- Sources ----------------------------------------------------------------
BB_CIRCULAR_LISTING = "https://www.bb.org.bd/en/index.php/mediaroom/circular"
BB_CIRCULAR_LISTING_BN = "https://www.bb.org.bd/bn/index.php/mediaroom/circular"
BFIU_LISTING = "https://www.bb.org.bd/en/index.php/mediaroom/circular"  # BFIU rows live in the same table
BASE_HOSTS = ("bb.org.bd", "www.bb.org.bd")

# --- Paths ------------------------------------------------------------------
PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parent
DATA_DIR = Path(os.environ.get("NIYOM_DATA_DIR", PROJECT_ROOT / "data"))
CACHE_DIR = DATA_DIR / "cache"
DB_PATH = Path(os.environ.get("NIYOM_DB", DATA_DIR / "niyom.db"))
REVIEW_QUEUE = PROJECT_ROOT / "review" / "queue.csv"

DISCLAIMER = (
    "Niyom is an open data project. It is NOT legal or compliance advice. "
    "Always verify against the original circular at its source URL before relying on it."
)
