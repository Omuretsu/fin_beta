from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date


@dataclass
class RegressionMetrics:
    as_of_date: str
    sample_count: int
    beta: float
    correlation: float
    r_squared: float
    alpha_daily: float
    volatility_annualized: float

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def to_returns(prices: dict[date, float]) -> dict[date, float]:
    ordered = sorted(prices.items())
    returns: dict[date, float] = {}
    for (previous_day, previous), (day, current) in zip(ordered, ordered[1:]):
        if previous > 0 and current > 0:
            returns[day] = current / previous - 1
    return returns


def sample_variance(values: list[float]) -> float:
    if len(values) < 2:
        return math.nan
    mean = sum(values) / len(values)
    return sum((value - mean) ** 2 for value in values) / (len(values) - 1)


def sample_covariance(left: list[float], right: list[float]) -> float:
    if len(left) != len(right) or len(left) < 2:
        return math.nan
    left_mean, right_mean = sum(left) / len(left), sum(right) / len(right)
    return sum((a - left_mean) * (b - right_mean) for a, b in zip(left, right)) / (len(left) - 1)


def calculate_regression(asset_prices: dict[date, float], benchmark_prices: dict[date, float], window: int) -> RegressionMetrics:
    asset_returns = to_returns(asset_prices)
    benchmark_returns = to_returns(benchmark_prices)
    common_days = sorted(set(asset_returns) & set(benchmark_returns))[-window:]
    if len(common_days) < 2:
        raise ValueError(f"有効サンプル数が不足しています（{len(common_days)}件）。少なくとも2件必要です。")
    asset = [asset_returns[day] for day in common_days]
    benchmark = [benchmark_returns[day] for day in common_days]
    benchmark_var = sample_variance(benchmark)
    if not math.isfinite(benchmark_var) or benchmark_var == 0:
        raise ValueError("ベンチマークの分散が0のため、ベータを計算できません。")
    asset_var = sample_variance(asset)
    cov = sample_covariance(asset, benchmark)
    beta = cov / benchmark_var
    correlation = cov / math.sqrt(asset_var * benchmark_var) if asset_var > 0 else math.nan
    alpha = sum(asset) / len(asset) - beta * (sum(benchmark) / len(benchmark))
    return RegressionMetrics(
        as_of_date=common_days[-1].isoformat(),
        sample_count=len(common_days),
        beta=beta,
        correlation=correlation,
        r_squared=correlation**2 if math.isfinite(correlation) else math.nan,
        alpha_daily=alpha,
        volatility_annualized=math.sqrt(asset_var) * math.sqrt(252) if asset_var >= 0 else math.nan,
    )


def portfolio_volatility(asset_prices: dict[str, dict[date, float]], weights: dict[str, float], window: int) -> tuple[float, int, str]:
    returns_by_symbol = {symbol: to_returns(prices) for symbol, prices in asset_prices.items() if weights.get(symbol, 0) > 0}
    if not returns_by_symbol:
        raise ValueError("ボラティリティを計算できる銘柄がありません。")
    common_days = sorted(set.intersection(*(set(series) for series in returns_by_symbol.values())))[-window:]
    if len(common_days) < 2:
        raise ValueError(f"共通する有効サンプル数が不足しています（{len(common_days)}件）。")
    portfolio_returns = [sum(weights[symbol] * series[day] for symbol, series in returns_by_symbol.items()) for day in common_days]
    return math.sqrt(sample_variance(portfolio_returns)) * math.sqrt(252), len(common_days), common_days[-1].isoformat()
