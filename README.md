# crypto_trader

Autonomous intraday crypto futures trading agent powered by Binance AI.

## Structure

```
skills/crypto-trader-pro/     ← Main trading skill
├── SKILL.md                  ← 8-layer event-driven workflow
├── references/
│   ├── signals.md            ← Technical signal definitions (EMA/RSI/MACD/VWAP)
│   ├── risk-rules.md         ← Kelly sizing, drawdown ladder, leverage rules
│   ├── event-sources.md      ← API sources: meme-rush, crypto-market-rank, smart money
│   ├── watchlist.md          ← Base symbols + rotation rules
│   └── research-log.md       ← Academic research log
paper-trading/                ← Paper trade session logs
├── trade-log.md
├── trades.jsonl
├── state.json
└── final-report.md
```

## Strategy Overview

- **Layer 1**: Event-driven scan — trending tokens, social hype, smart money inflow, meme narratives (dynamic watchlist)
- **Layer 2**: Technical confirmation — EMA/RSI/MACD/VWAP multi-timeframe signals
- **Layer 3–5**: Portfolio evaluation, order execution, exit management
- **Layer 6–8**: Trade logging, daily performance review, weekly research loop

## Risk Rules

- Max drawdown: 20% NAV (with graduated response ladder)
- Max single position: 15% NAV
- Max simultaneous positions: 8
- Default leverage: 5x
- Stop-loss required on every entry
