from __future__ import annotations

import csv
import time
from datetime import date
from pathlib import Path

from .settings import CACHE_DIR, CACHE_MAX_AGE_SECONDS


def _cache_path(symbol: str) -> Path:
    safe_name = symbol.replace("^", "index_").replace("/", "_")
    return CACHE_DIR / f"{safe_name}.csv"


def _read_cache(path: Path) -> dict[date, float]:
    with path.open("r", encoding="utf-8", newline="") as file:
        return {date.fromisoformat(row["date"]): float(row["close"]) for row in csv.DictReader(file)}


def _write_cache(path: Path, prices: dict[date, float]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=("date", "close"))
        writer.writeheader()
        writer.writerows({"date": day.isoformat(), "close": close} for day, close in sorted(prices.items()))


def get_adjusted_close(symbol: str) -> dict[date, float]:
    path = _cache_path(symbol)
    if path.exists() and time.time() - path.stat().st_mtime < CACHE_MAX_AGE_SECONDS:
        return _read_cache(path)
    try:
        import yfinance as yf
    except ImportError as exc:
        raise RuntimeError("市場データ取得には yfinance が必要です。`pip install -r requirements.txt` を実行してください。") from exc
    history = yf.Ticker(symbol).history(period="2y", auto_adjust=True, actions=False)
    if history.empty or "Close" not in history:
        raise ValueError(f"{symbol} の価格データを取得できませんでした。symbol_overrides.json を確認してください。")
    prices = {index.date(): float(value) for index, value in history["Close"].items() if float(value) > 0}
    if len(prices) < 3:
        raise ValueError(f"{symbol} の価格データが不足しています。")
    _write_cache(path, prices)
    return prices
