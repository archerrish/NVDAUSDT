from dataclasses import dataclass, field
from typing import List, Optional


@dataclass(frozen=True)
class Candle:
    ts: int
    open: float
    high: float
    low: float
    close: float
    volume_base: float = 0.0
    volume_quote: float = 0.0


@dataclass(frozen=True)
class RiskPlan:
    account_equity_usdt: float = 0.0
    risk_per_trade_pct: float = 0.5
    max_leverage: float = 3.0
    max_notional_usdt: float = 0.0


@dataclass(frozen=True)
class StrategyConfig:
    fast_ema: int = 20
    slow_ema: int = 50
    regime_ema: int = 200
    rsi_period: int = 14
    atr_period: int = 14
    donchian_period: int = 20
    volume_window: int = 20
    stop_atr: float = 2.2
    tp1_r: float = 1.2
    tp2_r: float = 2.4
    min_score: float = 6.5
    min_atr_pct: float = 0.001
    max_atr_pct: float = 0.08
    funding_extreme: float = 0.0015


@dataclass(frozen=True)
class Signal:
    side: str
    score: float
    confidence: str
    entry: float
    stop: Optional[float]
    take_profit_1: Optional[float]
    take_profit_2: Optional[float]
    trailing_stop: Optional[float]
    risk_per_unit: Optional[float]
    position_size: Optional[float]
    notional_usdt: Optional[float]
    leverage_used: Optional[float]
    atr_pct: Optional[float]
    rsi: Optional[float]
    funding_rate: Optional[float]
    reasons: List[str] = field(default_factory=list)
    invalidation: str = ""
