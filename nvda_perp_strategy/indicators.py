from typing import Iterable, List, Optional, Sequence, Tuple

from .models import Candle


def sma(values: Sequence[float], period: int) -> List[Optional[float]]:
    if period <= 0:
        raise ValueError("period must be positive")
    output: List[Optional[float]] = []
    running = 0.0
    for idx, value in enumerate(values):
        running += value
        if idx >= period:
            running -= values[idx - period]
        output.append(running / period if idx >= period - 1 else None)
    return output


def ema(values: Sequence[float], period: int) -> List[Optional[float]]:
    if period <= 0:
        raise ValueError("period must be positive")
    output: List[Optional[float]] = []
    multiplier = 2.0 / (period + 1)
    current: Optional[float] = None
    seed: List[float] = []
    for value in values:
        if current is None:
            seed.append(value)
            if len(seed) == period:
                current = sum(seed) / period
                output.append(current)
            else:
                output.append(None)
            continue
        current = (value - current) * multiplier + current
        output.append(current)
    return output


def rsi(values: Sequence[float], period: int = 14) -> List[Optional[float]]:
    if period <= 0:
        raise ValueError("period must be positive")
    if not values:
        return []

    output: List[Optional[float]] = [None]
    gains: List[float] = []
    losses: List[float] = []
    avg_gain: Optional[float] = None
    avg_loss: Optional[float] = None

    for idx in range(1, len(values)):
        change = values[idx] - values[idx - 1]
        gain = max(change, 0.0)
        loss = max(-change, 0.0)
        if avg_gain is None or avg_loss is None:
            gains.append(gain)
            losses.append(loss)
            if len(gains) < period:
                output.append(None)
                continue
            avg_gain = sum(gains) / period
            avg_loss = sum(losses) / period
        else:
            avg_gain = ((avg_gain * (period - 1)) + gain) / period
            avg_loss = ((avg_loss * (period - 1)) + loss) / period

        if avg_loss == 0:
            output.append(100.0)
        else:
            rs = avg_gain / avg_loss
            output.append(100.0 - (100.0 / (1.0 + rs)))
    return output


def atr(candles: Sequence[Candle], period: int = 14) -> List[Optional[float]]:
    if period <= 0:
        raise ValueError("period must be positive")
    if not candles:
        return []

    true_ranges: List[float] = []
    for idx, candle in enumerate(candles):
        if idx == 0:
            tr = candle.high - candle.low
        else:
            prev_close = candles[idx - 1].close
            tr = max(
                candle.high - candle.low,
                abs(candle.high - prev_close),
                abs(candle.low - prev_close),
            )
        true_ranges.append(tr)

    output: List[Optional[float]] = []
    current: Optional[float] = None
    for idx, tr in enumerate(true_ranges):
        if idx < period - 1:
            output.append(None)
            continue
        if current is None:
            current = sum(true_ranges[idx - period + 1 : idx + 1]) / period
        else:
            current = ((current * (period - 1)) + tr) / period
        output.append(current)
    return output


def macd(
    values: Sequence[float],
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> Tuple[List[Optional[float]], List[Optional[float]], List[Optional[float]]]:
    fast_ema = ema(values, fast)
    slow_ema = ema(values, slow)
    line: List[Optional[float]] = []
    compact_line: List[float] = []
    for fast_value, slow_value in zip(fast_ema, slow_ema):
        if fast_value is None or slow_value is None:
            line.append(None)
        else:
            value = fast_value - slow_value
            line.append(value)
            compact_line.append(value)

    compact_signal = ema(compact_line, signal)
    signal_line: List[Optional[float]] = []
    compact_idx = 0
    for value in line:
        if value is None:
            signal_line.append(None)
        else:
            signal_line.append(compact_signal[compact_idx])
            compact_idx += 1

    histogram: List[Optional[float]] = []
    for line_value, signal_value in zip(line, signal_line):
        histogram.append(
            None if line_value is None or signal_value is None else line_value - signal_value
        )
    return line, signal_line, histogram


def donchian(
    candles: Sequence[Candle], period: int
) -> Tuple[List[Optional[float]], List[Optional[float]]]:
    highs: List[Optional[float]] = []
    lows: List[Optional[float]] = []
    for idx in range(len(candles)):
        start = idx - period
        if start < 0:
            highs.append(None)
            lows.append(None)
            continue
        window = candles[start:idx]
        highs.append(max(c.high for c in window))
        lows.append(min(c.low for c in window))
    return highs, lows


def last_defined(values: Iterable[Optional[float]]) -> Optional[float]:
    for value in reversed(list(values)):
        if value is not None:
            return value
    return None

