from dataclasses import dataclass
from typing import List, Optional, Sequence

from .models import Candle, RiskPlan, StrategyConfig
from .strategy import build_signal


@dataclass(frozen=True)
class Trade:
    side: str
    entry_ts: int
    exit_ts: int
    entry: float
    exit: float
    r_multiple: float
    reason: str


@dataclass(frozen=True)
class BacktestResult:
    trades: List[Trade]
    win_rate: float
    avg_r: float
    expectancy_r: float
    max_drawdown_r: float


def run_backtest(
    candles: Sequence[Candle],
    config: StrategyConfig,
    risk_plan: RiskPlan,
    fee_rate: float = 0.0006,
    max_hold_bars: int = 32,
) -> BacktestResult:
    trades: List[Trade] = []
    warmup = max(config.regime_ema, config.slow_ema, config.donchian_period + 5)
    idx = warmup
    while idx < len(candles) - 2:
        signal = build_signal(
            candles[: idx + 1],
            candles[: idx + 1],
            config=config,
            risk_plan=risk_plan,
        )
        if signal.side == "FLAT" or signal.stop is None or signal.risk_per_unit is None:
            idx += 1
            continue

        entry_bar = candles[idx + 1]
        entry = entry_bar.open
        stop = signal.stop
        risk_per_unit = abs(entry - stop)
        if risk_per_unit <= 0:
            idx += 1
            continue
        if signal.side == "LONG":
            target = entry + config.tp2_r * risk_per_unit
        else:
            target = entry - config.tp2_r * risk_per_unit

        exit_price: Optional[float] = None
        exit_reason = "max_hold"
        exit_idx = min(idx + max_hold_bars, len(candles) - 1)
        for test_idx in range(idx + 1, min(idx + 1 + max_hold_bars, len(candles))):
            bar = candles[test_idx]
            if signal.side == "LONG":
                if bar.low <= stop:
                    exit_price = stop
                    exit_reason = "stop"
                    exit_idx = test_idx
                    break
                if bar.high >= target:
                    exit_price = target
                    exit_reason = "target"
                    exit_idx = test_idx
                    break
            else:
                if bar.high >= stop:
                    exit_price = stop
                    exit_reason = "stop"
                    exit_idx = test_idx
                    break
                if bar.low <= target:
                    exit_price = target
                    exit_reason = "target"
                    exit_idx = test_idx
                    break

        if exit_price is None:
            exit_price = candles[exit_idx].close

        fee_cost = (entry + exit_price) * fee_rate
        if signal.side == "LONG":
            pnl = exit_price - entry - fee_cost
        else:
            pnl = entry - exit_price - fee_cost
        r_multiple = pnl / risk_per_unit
        trades.append(
            Trade(
                side=signal.side,
                entry_ts=entry_bar.ts,
                exit_ts=candles[exit_idx].ts,
                entry=entry,
                exit=exit_price,
                r_multiple=r_multiple,
                reason=exit_reason,
            )
        )
        idx = max(exit_idx + 1, idx + 1)

    return summarize(trades)


def summarize(trades: List[Trade]) -> BacktestResult:
    if not trades:
        return BacktestResult(trades=[], win_rate=0.0, avg_r=0.0, expectancy_r=0.0, max_drawdown_r=0.0)

    wins = [trade for trade in trades if trade.r_multiple > 0]
    avg_r = sum(trade.r_multiple for trade in trades) / len(trades)
    equity = 0.0
    peak = 0.0
    max_drawdown = 0.0
    for trade in trades:
        equity += trade.r_multiple
        peak = max(peak, equity)
        max_drawdown = min(max_drawdown, equity - peak)
    return BacktestResult(
        trades=trades,
        win_rate=len(wins) / len(trades),
        avg_r=avg_r,
        expectancy_r=avg_r,
        max_drawdown_r=abs(max_drawdown),
    )

