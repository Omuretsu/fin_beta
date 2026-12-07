from datetime import date, timedelta
from unittest import TestCase

from finbeta.holdings import Holding
from finbeta.metrics import calculate_regression, portfolio_volatility


class MetricTests(TestCase):
    def setUp(self):
        self.days = [date(2026, 1, 1) + timedelta(days=i) for i in range(5)]
        self.benchmark = dict(zip(self.days, [100, 101, 99, 102, 103]))
        # Each daily asset return is twice the benchmark return: beta should be 2.
        self.asset = {self.days[0]: 100.0}
        for previous, current in zip(self.days, self.days[1:]):
            self.asset[current] = self.asset[previous] * (1 + 2 * (self.benchmark[current] / self.benchmark[previous] - 1))

    def test_regression(self):
        metrics = calculate_regression(self.asset, self.benchmark, 60)
        self.assertEqual(metrics.sample_count, 4)
        self.assertAlmostEqual(metrics.beta, 2.0, places=12)
        self.assertAlmostEqual(metrics.correlation, 1.0, places=12)
        self.assertAlmostEqual(metrics.r_squared, 1.0, places=12)
        self.assertAlmostEqual(metrics.alpha_daily, 0.0, places=12)

    def test_portfolio_volatility(self):
        volatility, samples, as_of = portfolio_volatility({"A": self.asset}, {"A": 1.0}, 60)
        self.assertEqual(samples, 4)
        self.assertEqual(as_of, self.days[-1].isoformat())
        self.assertGreater(volatility, 0)


class HoldingTests(TestCase):
    def test_symbol_for_japanese_stock(self):
        self.assertEqual(Holding("7203", "トヨタ", 1, 1, 1).symbol, "7203.T")
