import unittest

from pydantic import ValidationError

from app.core.schemas import BacktestCreate


class BacktestInputTests(unittest.TestCase):
    def test_request_fits_saved_run(self):
        request = {
            "name": " Research ",
            "strategy_type": "dip_buy",
            "symbols": ["IBM"],
            "start_date": "2025-01-01T00:00:00Z",
            "end_date": "2025-04-01T00:00:00Z",
            "initial_capital": "0.01",
        }
        for invalid in ({"initial_capital": "0.001"}, {"initial_capital": "1000000000000000000"},
                        {"name": " "}, {"name": "a" * 201}):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                BacktestCreate.model_validate(request | invalid)
        self.assertEqual(BacktestCreate.model_validate(request).name, "Research")

    def test_single_currency_basket(self):
        request = {
            "name": "India research",
            "strategy_type": "dip_buy",
            "start_date": "2025-01-01T00:00:00Z",
            "end_date": "2025-04-01T00:00:00Z",
        }
        with self.assertRaisesRegex(ValidationError, "currency"):
            BacktestCreate(**request, symbols=["IBM", "infy.ns"])
        with self.assertRaises(ValidationError):
            BacktestCreate(**request, symbols=["  "])
        indian = BacktestCreate(**request, symbols=[" infy.ns ", "RELIANCE.BO"])
        self.assertEqual(indian.symbols, ["INFY.NS", "RELIANCE.BO"])
        us = BacktestCreate(**request, symbols=["brk.b", "spy"])
        self.assertEqual(us.symbols, ["BRK.B", "SPY"])