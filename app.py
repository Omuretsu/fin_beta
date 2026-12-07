from __future__ import annotations

import json
import math
import mimetypes
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from finbeta.holdings import Holding, holdings_as_dicts, load_holdings
from finbeta.metrics import calculate_regression, portfolio_volatility
from finbeta.prices import get_adjusted_close
from finbeta.settings import BENCHMARKS, PROJECT_ROOT, WINDOWS

STATIC_DIR = PROJECT_ROOT / "static"


def finite(value: float | None) -> float | None:
    return value if value is not None and math.isfinite(value) else None


def position_with_trades(holdings: list[Holding], trades: list[dict]) -> list[dict]:
    positions = {
        holding.ticker: {
            "ticker": holding.ticker,
            "name": holding.name,
            "symbol": holding.symbol,
            "quantity": holding.quantity,
            "current_price": holding.current_price,
            "market_value": holding.market_value,
            "trade_quantity": 0.0,
        }
        for holding in holdings
    }
    for trade in trades:
        ticker = str(trade.get("ticker", "")).strip().upper()
        if not ticker:
            continue
        try:
            delta = float(trade.get("quantity", 0))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{ticker} の売買株数は数値で指定してください。") from exc
        if delta == 0:
            continue
        if ticker not in positions:
            name = str(trade.get("name") or ticker).strip()
            symbol = str(trade.get("symbol") or f"{ticker}.T").strip()
            positions[ticker] = {
                "ticker": ticker, "name": name, "symbol": symbol, "quantity": 0.0,
                "current_price": None, "market_value": 0.0, "trade_quantity": 0.0,
            }
        positions[ticker]["trade_quantity"] += delta
    for position in positions.values():
        position["quantity"] += position["trade_quantity"]
        if position["quantity"] < 0:
            raise ValueError(f"{position['ticker']} は保有数を超えて売却しています。")
    return [position for position in positions.values() if position["quantity"] > 0]


def analyze(payload: dict) -> dict:
    benchmark_name = str(payload.get("benchmark", "TOPIX"))
    if benchmark_name not in BENCHMARKS:
        raise ValueError("ベンチマークが不正です。")
    try:
        window = int(payload.get("window", 60))
    except (TypeError, ValueError) as exc:
        raise ValueError("期間は営業日数の整数で指定してください。") from exc
    if window not in WINDOWS:
        raise ValueError(f"期間は {', '.join(map(str, WINDOWS))} のいずれかにしてください。")
    try:
        scenario_return = float(payload.get("scenario_return", -0.1))
    except (TypeError, ValueError) as exc:
        raise ValueError("想定市場騰落率は数値で指定してください。") from exc

    holdings, source_file = load_holdings()
    positions = position_with_trades(holdings, payload.get("trades", []))
    symbols = {position["symbol"] for position in positions} | {BENCHMARKS[benchmark_name]}
    price_data: dict[str, dict] = {}
    fetch_errors: dict[str, str] = {}
    # Network fetches are independent; a small pool keeps a large holdings list responsive.
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {executor.submit(get_adjusted_close, symbol): symbol for symbol in symbols}
        for future in as_completed(futures):
            symbol = futures[future]
            try:
                price_data[symbol] = future.result()
            except Exception as exc:  # keep one bad ticker from invalidating the portfolio
                fetch_errors[symbol] = str(exc)
    benchmark_symbol = BENCHMARKS[benchmark_name]
    if benchmark_symbol not in price_data:
        raise ValueError(f"{benchmark_name} の価格データを取得できません: {fetch_errors.get(benchmark_symbol, '不明なエラー')}")

    results, warnings = [], []
    for position in positions:
        symbol = position["symbol"]
        if position["current_price"] is None:
            if symbol not in price_data:
                warnings.append({"ticker": position["ticker"], "message": fetch_errors.get(symbol, "価格データを取得できません")})
                continue
            position["current_price"] = list(sorted(price_data[symbol].items()))[-1][1]
        position["market_value"] = position["quantity"] * position["current_price"]
        if symbol not in price_data:
            warnings.append({"ticker": position["ticker"], "message": fetch_errors.get(symbol, "価格データを取得できません")})
            continue
        try:
            metric = calculate_regression(price_data[symbol], price_data[benchmark_symbol], window)
        except ValueError as exc:
            warnings.append({"ticker": position["ticker"], "message": str(exc)})
            continue
        results.append({**position, **metric.to_dict()})

    total_value = sum(position["market_value"] for position in positions if position["market_value"] is not None)
    covered_value = sum(position["market_value"] for position in results)
    for result in results:
        result["weight"] = result["market_value"] / total_value if total_value else 0
        result["beta_contribution"] = result["weight"] * result["beta"]
        result["scenario_pnl"] = result["market_value"] * result["beta"] * scenario_return
        for key in ("beta", "correlation", "r_squared", "alpha_daily", "volatility_annualized", "weight", "beta_contribution", "scenario_pnl"):
            result[key] = finite(result[key])

    weights = {result["symbol"]: result["weight"] for result in results}
    included_prices = {symbol: price_data[symbol] for symbol in weights}
    volatility, vol_samples, vol_as_of = None, None, None
    if included_prices:
        try:
            volatility, vol_samples, vol_as_of = portfolio_volatility(included_prices, weights, window)
        except ValueError as exc:
            warnings.append({"ticker": "PORTFOLIO", "message": str(exc)})
    portfolio = {
        "total_market_value": total_value,
        "covered_market_value": covered_value,
        "coverage_ratio": covered_value / total_value if total_value else 0,
        "beta": sum(result["beta_contribution"] for result in results if result["beta_contribution"] is not None),
        "scenario_pnl": sum(result["scenario_pnl"] for result in results if result["scenario_pnl"] is not None),
        "volatility_annualized": finite(volatility),
        "volatility_sample_count": vol_samples,
        "as_of_date": vol_as_of or max((result["as_of_date"] for result in results), default=None),
    }
    return {
        "source_file": str(source_file),
        "benchmark": benchmark_name,
        "benchmark_note": "TOPIXは1306.T（TOPIX連動ETF）の調整済み終値を代理系列として使用" if benchmark_name == "TOPIX" else None,
        "window": window,
        "scenario_return": scenario_return,
        "holdings_count": len(holdings),
        "positions": results,
        "portfolio": portfolio,
        "warnings": warnings,
    }


class AppHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        print(f"{self.address_string()} - {fmt % args}")

    def send_json(self, status: int, data: dict) -> None:
        encoded = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/holdings":
            try:
                holdings, source = load_holdings()
                self.send_json(HTTPStatus.OK, {"source_file": str(source), "holdings": holdings_as_dicts(holdings)})
            except (OSError, ValueError) as exc:
                self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return
        if path == "/":
            path = "/index.html"
        static_path = (STATIC_DIR / path.lstrip("/")).resolve()
        if STATIC_DIR not in static_path.parents or not static_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        content = static_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mimetypes.guess_type(static_path.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/analyze":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length) or b"{}")
            self.send_json(HTTPStatus.OK, analyze(payload))
        except (json.JSONDecodeError, ValueError, OSError) as exc:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception as exc:
            self.send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"予期しないエラー: {exc}"})


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 8000), AppHandler)
    print("fin_beta を http://127.0.0.1:8000 で起動しました。Ctrl+C で停止します。")
    server.serve_forever()
