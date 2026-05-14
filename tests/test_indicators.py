import unittest

from nvda_perp_strategy.indicators import atr, ema, rsi
from nvda_perp_strategy.models import Candle


class IndicatorTests(unittest.TestCase):
    def test_ema_seeds_after_period(self):
        values = [1, 2, 3, 4, 5]
        result = ema(values, 3)
        self.assertEqual(result[:2], [None, None])
        self.assertAlmostEqual(result[2], 2.0)
        self.assertAlmostEqual(result[-1], 4.0)

    def test_rsi_reaches_high_value_in_uptrend(self):
        values = list(range(1, 30))
        result = rsi(values, 14)
        self.assertIsNone(result[10])
        self.assertEqual(result[-1], 100.0)

    def test_atr_outputs_after_period(self):
        candles = [
            Candle(i, 10 + i, 11 + i, 9 + i, 10.5 + i)
            for i in range(20)
        ]
        result = atr(candles, 14)
        self.assertIsNone(result[12])
        self.assertIsNotNone(result[13])


if __name__ == "__main__":
    unittest.main()

