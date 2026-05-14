from typing import Optional, Tuple

from .models import RiskPlan


def size_position(
    entry: float,
    stop: float,
    risk_plan: RiskPlan,
) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    risk_per_unit = abs(entry - stop)
    if risk_per_unit <= 0 or risk_plan.account_equity_usdt <= 0:
        return None, None, None

    risk_budget = risk_plan.account_equity_usdt * (risk_plan.risk_per_trade_pct / 100.0)
    size = risk_budget / risk_per_unit
    notional = size * entry

    max_notional_by_leverage = risk_plan.account_equity_usdt * risk_plan.max_leverage
    caps = [cap for cap in [max_notional_by_leverage, risk_plan.max_notional_usdt] if cap > 0]
    if caps:
        notional_cap = min(caps)
        if notional > notional_cap:
            notional = notional_cap
            size = notional / entry

    leverage_used = notional / risk_plan.account_equity_usdt
    return size, notional, leverage_used

