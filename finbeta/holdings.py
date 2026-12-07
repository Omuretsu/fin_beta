from __future__ import annotations

import csv
import json
import re
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Iterable

from .settings import HOLDINGS_DIR, LOCAL_HOLDINGS_DIR, OVERRIDES_FILE

SBI_FILE_RE = re.compile(r"^保有証券_現物(?P<date>\d{8}).*\.csv$", re.IGNORECASE)


@dataclass
class Holding:
    ticker: str
    name: str
    quantity: float
    current_price: float
    market_value: float
    source_rows: int = 1

    @property
    def symbol(self) -> str:
        overrides = load_symbol_overrides()
        if self.ticker in overrides:
            return overrides[self.ticker]
        return f"{self.ticker}.T"

    def to_dict(self) -> dict:
        result = asdict(self)
        result["symbol"] = self.symbol
        return result


def load_symbol_overrides() -> dict[str, str]:
    if not OVERRIDES_FILE.exists():
        return {}
    try:
        data = json.loads(OVERRIDES_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"symbol_overrides.json を読み込めません: {exc}") from exc
    if not isinstance(data, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in data.items()):
        raise ValueError("symbol_overrides.json は {\"SBIコード\": \"Yahooシンボル\"} の形式にしてください")
    return data


def find_latest_holdings_file() -> Path:
    """Choose by export date embedded in SBI's filename, not filesystem mtime."""
    candidates: list[tuple[date, Path]] = []
    for directory in (HOLDINGS_DIR, LOCAL_HOLDINGS_DIR):
        if not directory.is_dir():
            continue
        for path in directory.iterdir():
            match = SBI_FILE_RE.match(path.name)
            if not match or not path.is_file():
                continue
            try:
                candidates.append((date.fromisoformat(f"{match['date'][:4]}-{match['date'][4:6]}-{match['date'][6:]}"), path))
            except ValueError:
                continue
    if not candidates:
        checked = f"{HOLDINGS_DIR} と {LOCAL_HOLDINGS_DIR}"
        raise FileNotFoundError(f"保有証券CSVが見つかりません。{checked} に 保有証券_現物yyyymmdd.csv を置いてください。")
    return max(candidates, key=lambda item: (item[0], item[1].stat().st_mtime))[1]


def parse_number(value: str) -> float:
    cleaned = value.strip().replace(",", "").replace("円", "")
    if cleaned in {"", "--", "-"}:
        return 0.0
    return float(cleaned.replace("+", ""))


def load_holdings(path: Path | None = None) -> tuple[list[Holding], Path]:
    path = path or find_latest_holdings_file()
    # utf-8-sig absorbs the BOM emitted by SBI's desktop app.
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        rows = list(csv.reader(file))
    if len(rows) < 2:
        raise ValueError("保有証券CSVに明細行がありません")

    # SBI exports duplicate labels. Column positions are stable in its current 現物 CSV:
    # code=4, name=5, quantity=8, current price=11, valuation=16.
    aggregated: dict[str, Holding] = {}
    for row in rows[1:]:
        if len(row) < 17:
            continue
        ticker, name = row[4].strip(), row[5].strip()
        if not ticker or not name:
            continue
        try:
            quantity = parse_number(row[8])
            price = parse_number(row[11])
            value = parse_number(row[16])
        except ValueError:
            continue
        if quantity <= 0:
            continue
        existing = aggregated.get(ticker)
        if existing:
            total_quantity = existing.quantity + quantity
            total_value = existing.market_value + value
            existing.quantity = total_quantity
            existing.market_value = total_value
            existing.current_price = total_value / total_quantity if total_quantity else price
            existing.source_rows += 1
        else:
            aggregated[ticker] = Holding(ticker, name, quantity, price, value)
    return sorted(aggregated.values(), key=lambda h: h.market_value, reverse=True), path


def holdings_as_dicts(holdings: Iterable[Holding]) -> list[dict]:
    return [holding.to_dict() for holding in holdings]
