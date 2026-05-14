import csv
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, Iterable, List, Optional

from .models import Candle


TIMEFRAME_SECONDS: Dict[str, int] = {
    "1m": 60,
    "3m": 180,
    "5m": 300,
    "15m": 900,
    "30m": 1800,
    "1H": 3600,
    "2H": 7200,
    "4H": 14400,
    "6H": 21600,
    "12H": 43200,
    "1D": 86400,
}

COINBASE_GRANULARITY: Dict[str, str] = {
    "1m": "ONE_MINUTE",
    "5m": "FIVE_MINUTE",
    "15m": "FIFTEEN_MINUTE",
    "30m": "THIRTY_MINUTE",
    "1H": "ONE_HOUR",
    "2H": "TWO_HOUR",
    "6H": "SIX_HOUR",
    "1D": "ONE_DAY",
}


class MarketDataError(RuntimeError):
    pass


def normalize_timeframe(value: str) -> str:
    value = value.strip()
    if value.endswith("h"):
        value = value[:-1] + "H"
    if value.endswith("d"):
        value = value[:-1] + "D"
    if value not in TIMEFRAME_SECONDS:
        raise ValueError(f"unsupported timeframe: {value}")
    return value


def http_get_json(url: str, params: Optional[Dict[str, object]] = None) -> object:
    query = urllib.parse.urlencode(params or {})
    full_url = f"{url}?{query}" if query else url
    request = urllib.request.Request(
        full_url,
        headers={
            "Accept": "application/json",
            "User-Agent": "nvda-perp-strategy/0.1",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise MarketDataError(f"HTTP {exc.code}: {body}") from exc
    except urllib.error.URLError as exc:
        raise MarketDataError(str(exc)) from exc


class BitgetClient:
    base_url = "https://api.bitget.com"

    def __init__(self, product_type: str = "USDT-FUTURES") -> None:
        self.product_type = product_type

    def candles(self, symbol: str, timeframe: str, limit: int = 300) -> List[Candle]:
        timeframe = normalize_timeframe(timeframe)
        payload = http_get_json(
            f"{self.base_url}/api/v2/mix/market/candles",
            {
                "symbol": symbol,
                "productType": self.product_type,
                "granularity": timeframe,
                "limit": str(min(limit, 1000)),
                "kLineType": "MARKET",
            },
        )
        if not isinstance(payload, dict) or payload.get("code") != "00000":
            raise MarketDataError(f"Bitget returned unexpected response: {payload}")
        rows = payload.get("data", [])
        return sorted((_parse_bitget_candle(row) for row in rows), key=lambda c: c.ts)

    def funding_rate(self, symbol: str) -> Optional[float]:
        payload = http_get_json(
            f"{self.base_url}/api/v2/mix/market/current-fund-rate",
            {"symbol": symbol, "productType": self.product_type},
        )
        if not isinstance(payload, dict) or payload.get("code") != "00000":
            return None
        data = payload.get("data") or []
        if not data:
            return None
        try:
            return float(data[0]["fundingRate"])
        except (KeyError, TypeError, ValueError):
            return None


class CoinbaseClient:
    base_url = "https://api.coinbase.com/api/v3/brokerage"

    def candles(self, product_id: str, timeframe: str, limit: int = 300) -> List[Candle]:
        timeframe = normalize_timeframe(timeframe)
        if timeframe not in COINBASE_GRANULARITY:
            raise ValueError(f"Coinbase public candles do not support {timeframe}")
        seconds = TIMEFRAME_SECONDS[timeframe]
        end = int(time.time())
        start = end - seconds * min(limit, 350)
        payload = http_get_json(
            f"{self.base_url}/market/products/{product_id}/candles",
            {
                "start": str(start),
                "end": str(end),
                "granularity": COINBASE_GRANULARITY[timeframe],
            },
        )
        if not isinstance(payload, dict):
            raise MarketDataError(f"Coinbase returned unexpected response: {payload}")
        rows = payload.get("candles", [])
        return sorted((_parse_coinbase_candle(row) for row in rows), key=lambda c: c.ts)

    def funding_rate(self, product_id: str) -> Optional[float]:
        payload = http_get_json(f"{self.base_url}/market/products/{product_id}")
        if not isinstance(payload, dict):
            return None
        details = payload.get("future_product_details") or {}
        try:
            return float(details["funding_rate"])
        except (KeyError, TypeError, ValueError):
            return None


def load_csv(path: str) -> List[Candle]:
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        candles = [_parse_csv_row(row) for row in reader]
    return sorted(candles, key=lambda c: c.ts)


def write_csv(path: str, candles: Iterable[Candle]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "timestamp",
                "open",
                "high",
                "low",
                "close",
                "volume_base",
                "volume_quote",
            ],
        )
        writer.writeheader()
        for candle in candles:
            writer.writerow(
                {
                    "timestamp": candle.ts,
                    "open": candle.open,
                    "high": candle.high,
                    "low": candle.low,
                    "close": candle.close,
                    "volume_base": candle.volume_base,
                    "volume_quote": candle.volume_quote,
                }
            )


def _parse_bitget_candle(row: List[str]) -> Candle:
    return Candle(
        ts=int(row[0]),
        open=float(row[1]),
        high=float(row[2]),
        low=float(row[3]),
        close=float(row[4]),
        volume_base=float(row[5]) if len(row) > 5 else 0.0,
        volume_quote=float(row[6]) if len(row) > 6 else 0.0,
    )


def _parse_coinbase_candle(row: Dict[str, str]) -> Candle:
    return Candle(
        ts=int(row["start"]) * 1000,
        open=float(row["open"]),
        high=float(row["high"]),
        low=float(row["low"]),
        close=float(row["close"]),
        volume_base=float(row.get("volume", 0.0)),
        volume_quote=0.0,
    )


def _parse_csv_row(row: Dict[str, str]) -> Candle:
    ts_raw = row.get("timestamp") or row.get("ts") or row.get("time")
    if ts_raw is None:
        raise ValueError("CSV must include timestamp, ts, or time column")
    ts = int(float(ts_raw))
    if ts < 10_000_000_000:
        ts *= 1000
    return Candle(
        ts=ts,
        open=float(row["open"]),
        high=float(row["high"]),
        low=float(row["low"]),
        close=float(row["close"]),
        volume_base=float(row.get("volume_base") or row.get("volume") or 0.0),
        volume_quote=float(row.get("volume_quote") or 0.0),
    )

