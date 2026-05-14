# NVDA PERP Signal Strategy

这是一个用于 `NVDA PERP` / `NVDAUSDT` 永续合约的保守信号工具。它会拉取公开 K 线，输出 `LONG`、`SHORT` 或 `FLAT`，并给出入场价、止损、止盈、仓位大小和触发理由。

默认只生成信号和回测，不自动下单。永续合约有爆仓、滑点、资金费率、交易所规则和地区限制风险，先纸面交易和小额验证。

## 支持范围

- Bitget: 默认 `NVDAUSDT`、`USDT-FUTURES`。
- Coinbase: 默认 `NVDA-PERP-INTX`，但永续合约需要账户和地区符合资格。
- Python: 只使用标准库，当前机器的 Python 3.9 可直接运行。

## 快速开始

```bash
python3 -m nvda_perp_strategy signal
```

用 Coinbase 公共行情试跑：

```bash
python3 -m nvda_perp_strategy signal --exchange coinbase --symbol NVDA-PERP-INTX
```

每 60 秒观察一次，只在信号方向变化时打印：

```bash
python3 -m nvda_perp_strategy watch --interval 60
```

导出最近 K 线：

```bash
python3 -m nvda_perp_strategy export-csv --out data/nvdausdt_15m.csv
```

回测最近公开 K 线：

```bash
python3 -m nvda_perp_strategy backtest
```

## 配置

复制 `config.example.json` 后修改资金和风险参数：

```json
{
  "risk": {
    "account_equity_usdt": 1000,
    "risk_per_trade_pct": 0.5,
    "max_leverage": 3,
    "max_notional_usdt": 1000
  }
}
```

运行时指定配置：

```bash
python3 -m nvda_perp_strategy --config config.example.json signal
```

## 信号解释

- `LONG`: 策略允许做多。按输出的 `entry`、`stop`、`tp1`、`tp2` 执行计划。
- `SHORT`: 策略允许做空。
- `FLAT`: 没有交易优势，空仓或只管理已有仓位。

策略逻辑见 [docs/strategy.md](/Users/xie/Documents/New project 4/docs/strategy.md)。

## 当前校准

默认参数已经用 Bitget `NVDAUSDT` 最近 1000 根 15m 公开 K 线做过一次快速参数检查。宽松阈值会产生较多假突破，默认已调成更保守的 `min_score=6.5`、`stop_atr=2.2`、`tp2_r=2.4`。

## 重要限制

- 这不是收益保证，也不是个性化投资建议。
- 回测只使用近期公开 K 线，不能代表全部市场状态。
- Coinbase 永续合约对地区有限制；Bitget 合约档位和保证金规则会调整。
- 真正自动下单前，需要加入交易所 API 密钥管理、订单确认、限价/滑点保护、异常熔断和日志审计。
