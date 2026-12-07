from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_HOLDINGS_DIR = Path("/Users/takumi/Documents/05_買い物/証券")
LOCAL_HOLDINGS_DIR = PROJECT_ROOT / "data" / "holdings"
CACHE_DIR = PROJECT_ROOT / ".cache" / "prices"
OVERRIDES_FILE = PROJECT_ROOT / "symbol_overrides.json"
HOLDINGS_DIR = Path(os.environ.get("FIN_BETA_HOLDINGS_DIR", DEFAULT_HOLDINGS_DIR))

WINDOWS = (60, 120, 250)
BENCHMARKS = {
    # Yahoo Finance does not publish a usable TOPIX index history. 1306.T is a
    # liquid TOPIX-linked ETF and, like individual securities, has adjusted
    # prices available. The UI deliberately identifies it as a proxy.
    "TOPIX": "1306.T",
    "NIKKEI225": "^N225",
}
CACHE_MAX_AGE_SECONDS = 6 * 60 * 60
