import argparse
import json
import sys
import time
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .backtest import run_backtest
from .market_data import BitgetClient, CoinbaseClient, load_csv, write_csv
from .models import Candle, RiskPlan, StrategyConfig
from .strategy import build_signal


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="nvda-perp",
        description="NVDA PERP signal, risk plan, and backtest tool.",
    )
    parser.add_argument("--config", default="config.example.json", help="JSON config path")
    subparsers = parser.add_subparsers(dest="command", required=True)

    signal_parser = subparsers.add_parser("signal", help="Print one current signal")
    add_market_args(signal_parser)
    signal_parser.add_argument("--json", action="store_true", help="Output raw JSON")

    watch_parser = subparsers.add_parser("watch", help="Poll market data and print signal changes")
    add_market_args(watch_parser)
    watch_parser.add_argument("--interval", type=int, default=60, help="Polling seconds")

    backtest_parser = subparsers.add_parser("backtest", help="Run a simple historical backtest")
    add_market_args(backtest_parser)
    backtest_parser.add_argument("--fee-rate", type=float, default=0.0006)
    backtest_parser.add_argument("--max-hold-bars", type=int, default=32)

    export_parser = subparsers.add_parser("export-csv", help="Export recent public candles to CSV")
    add_market_args(export_parser)
    export_parser.add_argument("--out", required=True, help="Output CSV path")

    args = parser.parse_args(argv)
    settings = load_settings(args.config)

    if args.command == "signal":
        candles, higher, funding = load_market(args, settings)
        signal = build_signal(
            candles,
            higher,
            strategy_config(settings),
            risk_plan(settings),
            funding,
        )
        if args.json:
            print(json.dumps(asdict(signal), ensure_ascii=False, indent=2))
        else:
            print_signal(signal, candles[-1])
        return 0

    if args.command == "watch":
        last_side = None
        while True:
            candles, higher, funding = load_market(args, settings)
            signal = build_signal(
                candles,
                higher,
                strategy_config(settings),
                risk_plan(settings),
                funding,
            )
            if signal.side != last_side:
                print_signal(signal, candles[-1])
                last_side = signal.side
            time.sleep(max(args.interval, 5))

    if args.command == "backtest":
        candles, _, _ = load_market(args, settings, include_higher=False)
        result = run_backtest(
            candles,
            strategy_config(settings),
            risk_plan(settings),
            fee_rate=args.fee_rate,
            max_hold_bars=args.max_hold_bars,
        )
        print_backtest(result)
        return 0

    if args.command == "export-csv":
        candles, _, _ = load_market(args, settings, include_higher=False)
        write_csv(args.out, candles)
        print(f"exported {len(candles)} candles to {args.out}")
        return 0

    return 1


def add_market_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--exchange", choices=["bitget", "coinbase"])
    parser.add_argument("--symbol", help="Bitget symbol like NVDAUSDT or Coinbase product like NVDA-PERP-INTX")
    parser.add_argument("--product-type", help="Bitget product type, default USDT-FUTURES")
    parser.add_argument("--timeframe", help="Signal timeframe, e.g. 15m")
    parser.add_argument("--higher-timeframe", help="Trend timeframe, e.g. 1H")
    parser.add_argument("--bars", type=int, help="Number of signal candles")
    parser.add_argument("--higher-bars", type=int, help="Number of trend candles")
    parser.add_argument("--csv", help="Use local CSV candles instead of exchange data")
    parser.add_argument("--higher-csv", help="Optional local CSV for higher timeframe")


def load_settings(path: str) -> Dict[str, Any]:
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return {}


def setting(args: argparse.Namespace, settings: Dict[str, Any], name: str, default: Any) -> Any:
    cli_value = getattr(args, name.replace("-", "_"), None)
    return cli_value if cli_value is not None else settings.get(name.replace("-", "_"), default)


def strategy_config(settings: Dict[str, Any]) -> StrategyConfig:
    data = settings.get("strategy", {})
    valid = StrategyConfig.__dataclass_fields__
    return StrategyConfig(**{key: value for key, value in data.items() if key in valid})


def risk_plan(settings: Dict[str, Any]) -> RiskPlan:
    data = settings.get("risk", {})
    valid = RiskPlan.__dataclass_fields__
    return RiskPlan(**{key: value for key, value in data.items() if key in valid})


def load_market(
    args: argparse.Namespace,
    settings: Dict[str, Any],
    include_higher: bool = True,
) -> tuple:
    exchange = setting(args, settings, "exchange", "bitget")
    symbol = setting(
        args,
        settings,
        "symbol",
        "NVDAUSDT" if exchange == "bitget" else "NVDA-PERP-INTX",
    )
    timeframe = setting(args, settings, "timeframe", "15m")
    higher_timeframe = setting(args, settings, "higher-timeframe", "1H")
    bars = int(setting(args, settings, "bars", 300))
    higher_bars = int(setting(args, settings, "higher-bars", 300))

    if args.csv:
        candles = load_csv(args.csv)
    elif exchange == "bitget":
        client = BitgetClient(setting(args, settings, "product-type", "USDT-FUTURES"))
        candles = client.candles(symbol, timeframe, bars)
    else:
        client = CoinbaseClient()
        candles = client.candles(symbol, timeframe, bars)

    higher: Optional[List[Candle]] = None
    if include_higher:
        if args.higher_csv:
            higher = load_csv(args.higher_csv)
        elif exchange == "bitget":
            client = BitgetClient(setting(args, settings, "product-type", "USDT-FUTURES"))
            higher = client.candles(symbol, higher_timeframe, higher_bars)
        else:
            client = CoinbaseClient()
            higher = client.candles(symbol, higher_timeframe, higher_bars)

    funding: Optional[float] = None
    if not args.csv:
        if exchange == "bitget":
            funding = BitgetClient(setting(args, settings, "product-type", "USDT-FUTURES")).funding_rate(symbol)
        else:
            funding = CoinbaseClient().funding_rate(symbol)
    return candles, higher, funding


def print_signal(signal: Any, candle: Candle) -> None:
    timestamp = datetime.fromtimestamp(candle.ts / 1000, tz=timezone.utc).isoformat()
    print(f"[{timestamp}] SIGNAL {signal.side} score={signal.score:.1f} confidence={signal.confidence}")
    print(f"entry={signal.entry:.4f}")
    if signal.stop is not None:
        print(
            "stop={:.4f} tp1={:.4f} tp2={:.4f} trail={:.4f}".format(
                signal.stop,
                signal.take_profit_1,
                signal.take_profit_2,
                signal.trailing_stop,
            )
        )
    if signal.position_size is not None:
        print(
            "size={:.6f} notional={:.2f} USDT leverage={:.2f}x".format(
                signal.position_size,
                signal.notional_usdt,
                signal.leverage_used,
            )
        )
    if signal.atr_pct is not None:
        print(f"ATR%={signal.atr_pct:.3%}")
    if signal.rsi is not None:
        print(f"RSI={signal.rsi:.1f}")
    if signal.funding_rate is not None:
        print(f"funding={signal.funding_rate:.4%}")
    print("reasons:")
    for reason in signal.reasons:
        print(f"- {reason}")
    print(f"invalidation: {signal.invalidation}")


def print_backtest(result: Any) -> None:
    print(f"trades={len(result.trades)}")
    print(f"win_rate={result.win_rate:.2%}")
    print(f"avg_r={result.avg_r:.3f}")
    print(f"expectancy_r={result.expectancy_r:.3f}")
    print(f"max_drawdown_r={result.max_drawdown_r:.3f}")
    for trade in result.trades[-10:]:
        entry_time = datetime.fromtimestamp(trade.entry_ts / 1000, tz=timezone.utc).isoformat()
        exit_time = datetime.fromtimestamp(trade.exit_ts / 1000, tz=timezone.utc).isoformat()
        print(
            f"{trade.side} {entry_time} -> {exit_time} entry={trade.entry:.4f} "
            f"exit={trade.exit:.4f} R={trade.r_multiple:.2f} {trade.reason}"
        )


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

