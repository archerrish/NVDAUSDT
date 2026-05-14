import unittest

from nvda_perp_strategy.models import Candle, RiskPlan, StrategyConfig
from nvda_perp_strategy.strategy import build_signal


def trend_candles(count=260, start=100.0, step=0.35):
    candles = []
    price = start
    for idx in range(count):
        open_price = price
        close = price + step
        high = close + 0.2
        low = open_price - 0.2
        candles.append(
            Candle(
                ts=idx * 900_000,
                open=open_price,
                high=high,
                low=low,
                close=close,
                volume_base=1000 + idx,
                volume_quote=(1000 + idx) * close,
            )
        )
        price = close
    return candles


class StrategyTests(unittest.TestCase):
    def test_flat_when_not_enough_data(self):
        candles = trend_candles(20)
        signal = build_signal(candles)
        self.assertEqual(signal.side, "FLAT")

    def test_generates_long_on_clean_breakout(self):
        candles = trend_candles()
        last = candles[-1]
        candles[-1] = Candle(
            ts=last.ts,
            open=last.open,
            high=last.high + 4,
            low=last.low,
            close=last.close + 4,
            volume_base=5000,
            volume_quote=5000 * (last.close + 4),
        )
        signal = build_signal(
            candles,
            candles,
            StrategyConfig(min_score=4.0),
            RiskPlan(account_equity_usdt=1000, risk_per_trade_pct=0.5, max_leverage=3),
        )
        self.assertEqual(signal.side, "LONG")
        self.assertIsNotNone(signal.stop)
        self.assertIsNotNone(signal.position_size)


if __name__ == "__main__":
    unittest.main()

