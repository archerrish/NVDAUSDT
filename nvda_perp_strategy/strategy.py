from typing import List, Optional, Sequence, Tuple

from .indicators import atr, donchian, ema, macd, rsi, sma
from .models import Candle, RiskPlan, Signal, StrategyConfig
from .risk import size_position


def build_signal(
    candles: Sequence[Candle],
    higher_candles: Optional[Sequence[Candle]] = None,
    config: StrategyConfig = StrategyConfig(),
    risk_plan: RiskPlan = RiskPlan(),
    funding_rate: Optional[float] = None,
) -> Signal:
    min_needed = max(
        config.regime_ema,
        config.slow_ema,
        config.donchian_period + 2,
        config.atr_period + 2,
        config.rsi_period + 2,
    )
    if len(candles) < min_needed:
        return _flat(
            candles[-1].close if candles else 0.0,
            funding_rate,
            ["K线数量不足，无法生成可靠信号"],
        )

    closes = [c.close for c in candles]
    fast = ema(closes, config.fast_ema)
    slow = ema(closes, config.slow_ema)
    atr_values = atr(candles, config.atr_period)
    rsi_values = rsi(closes, config.rsi_period)
    _, _, macd_hist = macd(closes)
    upper, lower = donchian(candles, config.donchian_period)
    volumes = [c.volume_quote if c.volume_quote > 0 else c.volume_base for c in candles]
    volume_avg = sma(volumes, config.volume_window)

    idx = len(candles) - 1
    candle = candles[idx]
    current_atr = atr_values[idx]
    current_rsi = rsi_values[idx]
    current_fast = fast[idx]
    current_slow = slow[idx]
    current_hist = macd_hist[idx]
    current_upper = upper[idx]
    current_lower = lower[idx]
    current_volume_avg = volume_avg[idx]

    if None in (
        current_atr,
        current_rsi,
        current_fast,
        current_slow,
        current_hist,
        current_upper,
        current_lower,
    ):
        return _flat(candle.close, funding_rate, ["指标尚未完成预热"])

    atr_pct = current_atr / candle.close if candle.close else 0.0
    if atr_pct < config.min_atr_pct:
        return _flat(
            candle.close,
            funding_rate,
            [f"波动率过低 ATR%={atr_pct:.3%}，容易被手续费和滑点吃掉"],
            atr_pct,
            current_rsi,
        )
    if atr_pct > config.max_atr_pct:
        return _flat(
            candle.close,
            funding_rate,
            [f"波动率过高 ATR%={atr_pct:.3%}，优先等风险收敛"],
            atr_pct,
            current_rsi,
        )

    regime, regime_reason = _higher_timeframe_regime(
        higher_candles or candles,
        config.slow_ema,
        config.regime_ema,
    )
    long_score = 0.0
    short_score = 0.0
    long_reasons: List[str] = []
    short_reasons: List[str] = []

    if regime > 0:
        long_score += 2.0
        long_reasons.append(regime_reason)
    elif regime < 0:
        short_score += 2.0
        short_reasons.append(regime_reason)
    else:
        long_reasons.append(regime_reason)
        short_reasons.append(regime_reason)

    if candle.close > current_fast > current_slow:
        long_score += 1.0
        long_reasons.append("短周期价格站上 EMA20/EMA50")
    if candle.close < current_fast < current_slow:
        short_score += 1.0
        short_reasons.append("短周期价格跌破 EMA20/EMA50")

    if 52 <= current_rsi <= 72:
        long_score += 1.0
        long_reasons.append(f"RSI={current_rsi:.1f}，多头动能健康")
    if 28 <= current_rsi <= 48:
        short_score += 1.0
        short_reasons.append(f"RSI={current_rsi:.1f}，空头动能健康")

    if current_hist > 0:
        long_score += 1.0
        long_reasons.append("MACD 柱体为正")
    elif current_hist < 0:
        short_score += 1.0
        short_reasons.append("MACD 柱体为负")

    if candle.close > current_upper:
        long_score += 1.5
        long_reasons.append("收盘价突破 Donchian 上轨")
    if candle.close < current_lower:
        short_score += 1.5
        short_reasons.append("收盘价跌破 Donchian 下轨")

    if current_volume_avg and current_volume_avg > 0:
        volume_ratio = volumes[idx] / current_volume_avg
        if volume_ratio >= 1.05 and candle.close > candle.open:
            long_score += 0.5
            long_reasons.append(f"成交量放大 {volume_ratio:.2f}x 且阳线")
        if volume_ratio >= 1.05 and candle.close < candle.open:
            short_score += 0.5
            short_reasons.append(f"成交量放大 {volume_ratio:.2f}x 且阴线")

    if funding_rate is not None:
        if funding_rate > config.funding_extreme:
            long_score -= 1.0
            long_reasons.append(f"资金费率偏高 {funding_rate:.4%}，追多降权")
        if funding_rate < -config.funding_extreme:
            short_score -= 1.0
            short_reasons.append(f"资金费率偏低 {funding_rate:.4%}，追空降权")

    if long_score >= config.min_score and long_score > short_score + 0.5:
        return _directional_signal(
            "LONG",
            long_score,
            candle,
            candles,
            current_atr,
            atr_pct,
            current_rsi,
            funding_rate,
            config,
            risk_plan,
            long_reasons,
        )
    if short_score >= config.min_score and short_score > long_score + 0.5:
        return _directional_signal(
            "SHORT",
            short_score,
            candle,
            candles,
            current_atr,
            atr_pct,
            current_rsi,
            funding_rate,
            config,
            risk_plan,
            short_reasons,
        )

    reasons = [
        f"多头分 {long_score:.1f} / 空头分 {short_score:.1f}，未达到入场阈值 {config.min_score:.1f}",
        regime_reason,
    ]
    return _flat(candle.close, funding_rate, reasons, atr_pct, current_rsi)


def _higher_timeframe_regime(
    candles: Sequence[Candle], slow_period: int, regime_period: int
) -> Tuple[int, str]:
    if len(candles) < regime_period + 3:
        return 0, "高周期数据不足，趋势过滤保持中性"

    closes = [c.close for c in candles]
    slow = ema(closes, slow_period)
    regime = ema(closes, regime_period)
    last_slow = slow[-1]
    last_regime = regime[-1]
    prev_slow = slow[-4]
    if last_slow is None or last_regime is None or prev_slow is None:
        return 0, "高周期趋势均线尚未完成预热"

    if closes[-1] > last_slow > last_regime and last_slow > prev_slow:
        return 1, "高周期 EMA50 在 EMA200 上方且斜率向上"
    if closes[-1] < last_slow < last_regime and last_slow < prev_slow:
        return -1, "高周期 EMA50 在 EMA200 下方且斜率向下"
    return 0, "高周期趋势不明确，等待方向确认"


def _directional_signal(
    side: str,
    score: float,
    candle: Candle,
    candles: Sequence[Candle],
    current_atr: float,
    atr_pct: float,
    current_rsi: float,
    funding_rate: Optional[float],
    config: StrategyConfig,
    risk_plan: RiskPlan,
    reasons: List[str],
) -> Signal:
    entry = candle.close
    lookback = candles[-8:]
    if side == "LONG":
        swing = min(c.low for c in lookback)
        stop = max(swing, entry - config.stop_atr * current_atr)
        if entry - stop < 0.7 * current_atr:
            stop = entry - 0.9 * current_atr
        risk_per_unit = entry - stop
        take_profit_1 = entry + config.tp1_r * risk_per_unit
        take_profit_2 = entry + config.tp2_r * risk_per_unit
        trailing_stop = entry - current_atr
        invalidation = "15m 收盘跌回 EMA20 下方，或触发止损后不立即反手"
    else:
        swing = max(c.high for c in lookback)
        stop = min(swing, entry + config.stop_atr * current_atr)
        if stop - entry < 0.7 * current_atr:
            stop = entry + 0.9 * current_atr
        risk_per_unit = stop - entry
        take_profit_1 = entry - config.tp1_r * risk_per_unit
        take_profit_2 = entry - config.tp2_r * risk_per_unit
        trailing_stop = entry + current_atr
        invalidation = "15m 收盘重新站回 EMA20 上方，或触发止损后不立即反手"

    size, notional, leverage_used = size_position(entry, stop, risk_plan)
    confidence = "high" if score >= config.min_score + 2 else "medium"
    return Signal(
        side=side,
        score=score,
        confidence=confidence,
        entry=entry,
        stop=stop,
        take_profit_1=take_profit_1,
        take_profit_2=take_profit_2,
        trailing_stop=trailing_stop,
        risk_per_unit=risk_per_unit,
        position_size=size,
        notional_usdt=notional,
        leverage_used=leverage_used,
        atr_pct=atr_pct,
        rsi=current_rsi,
        funding_rate=funding_rate,
        reasons=reasons,
        invalidation=invalidation,
    )


def _flat(
    entry: float,
    funding_rate: Optional[float],
    reasons: List[str],
    atr_pct: Optional[float] = None,
    current_rsi: Optional[float] = None,
) -> Signal:
    return Signal(
        side="FLAT",
        score=0.0,
        confidence="none",
        entry=entry,
        stop=None,
        take_profit_1=None,
        take_profit_2=None,
        trailing_stop=None,
        risk_per_unit=None,
        position_size=None,
        notional_usdt=None,
        leverage_used=None,
        atr_pct=atr_pct,
        rsi=current_rsi,
        funding_rate=funding_rate,
        reasons=reasons,
        invalidation="无交易信号时保持空仓或只管理已有仓位",
    )

