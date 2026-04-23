---
name: crypto-trader-pro
description: Fully autonomous crypto trading agent for intraday futures (long/short) across major and altcoin pairs on Binance. Handles event-driven market scanning (social sentiment, smart money, trending narratives), portfolio management, position sizing, risk controls, trade execution via binance-cli, trade logging, and self-improvement via research. Use when the user asks to run automated trading, manage a crypto portfolio, execute futures trades, perform risk management, or when the agent needs to act as an autonomous intraday trader making buy/sell decisions independently.
---

# Crypto Trader Pro

Autonomous intraday futures trading agent. Acts like a subjective trader — first scans market sentiment, hot narratives, and smart money flows, then applies technical signals to find precise entries. Executes via binance-cli, enforces risk rules, logs every decision, and periodically researches academic literature to evolve strategy.

## Core Parameters

- Max drawdown tolerance: 20% of starting NAV (dynamic, see risk rules)
- Default leverage: 5x (adjustable per market regime)
- Trade frequency: intraday (1m–1h signals)
- Markets: BTC, ETH major + rotating altcoin watchlist (event-driven)
- Execution: fully automatic — no user confirmation required

## Workflow

### Layer 1 — Event-Driven Scan (every 30 min)

Run before any technical analysis.
Goal: build a DYNAMIC candidate list + Sentiment Snapshot.
Full API endpoints and scoring rules → see `references/event-sources.md`.

Step 1: Build dynamic candidate list (replaces static watchlist)
Call these 5 sources in parallel:
- Source 1: crypto-market-rank Trending Tokens API (Solana + BSC)
- Source 2: crypto-market-rank Social Hype Leaderboard API (Solana + BSC)
- Source 3: crypto-market-rank Smart Money Inflow Rank API (Solana + BSC, 1h)
- Source 4: meme-rush Topic Rush API (Latest + Rising, Solana + BSC, sort by net inflow)
- Source 5: meme-rush Meme Rank API (BSC Pulse top memes)

Collect ALL returned symbols. Filter out:
- Blocklisted symbols (from state.json blocklist)
- 24h volume < $5M
- Token age < 30 days (launchTime check)

Always include base watchlist regardless of Sources: BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT.
Meme coins and narrative tokens are dynamically included if they appear in Sources 1–5.

Step 2: Score each candidate → Sentiment Score
- Apply scoring table from `references/event-sources.md`
- Sentiment Score >= 4 → proceed to Layer 2
- Sentiment Score <= 0 → skip this cycle
- Negative event flag → blocklist 24h

Step 3: Fetch news for top candidates (score >= 3 only, to limit calls)
- web_search: "[SYMBOL] news today", "crypto hack exploit today"
- Flag negative events immediately

Step 4: Select top 12 by Sentiment Score → pass to Layer 2

Step 5: Save snapshot to `memory/sentiment-YYYY-MM-DD-HH.json`

### Layer 2 — Technical Confirmation (only for high-sentiment symbols)

For each symbol that passed Layer 1 (score >= 4):

- Fetch OHLCV via binance-cli (1m, 5m, 15m, 1h candles)
- Compute signals defined in `references/signals.md`
- Calculate Technical Score (0–10)
- Calculate Combined Score = Sentiment Score + Technical Score

Only enter if Combined Score >= 9 (out of max 18).

### Layer 3 — Portfolio Evaluation

Read current open positions via `binance-cli futures positions`. Compute:

- Current NAV = wallet balance + unrealized PnL
- Current drawdown = (peak NAV − current NAV) / peak NAV
- Per-position risk = unrealized loss / NAV

Apply rules from `references/risk-rules.md` before opening new trades.

### Layer 4 — Signal → Decision

For top Combined Score symbols without an existing position:

- Confirm signal on 3 timeframes (1m, 5m, 15m align)
- Check funding rate — skip if funding > 0.1% per 8h against direction
- Determine side (LONG / SHORT) from technical signal
- Calculate position size from `references/risk-rules.md` (Kelly / volatility-weighted)
- Place order via binance-cli

### Layer 5 — Exit Management (every cycle)

For each open position check:

- Take-profit hit (defined at entry)
- Stop-loss hit (dynamic trailing or fixed, per risk rules)
- Signal reversal
- Sentiment Score flipped negative (event-driven exit)
- Max hold time exceeded (default 4h intraday)

Close position if any exit condition is true.

### Layer 6 — Trade Logging

After every open/close event, append to `memory/trades.jsonl`:

```json
{"ts": "ISO8601", "symbol": "BTCUSDT", "side": "LONG", "entry": 0.0, "exit": 0.0,
 "pnl_pct": 0.0, "sentiment_score": 0, "technical_score": 0,
 "reason_open": "...", "reason_close": "...", "signals": {}}
```

### Layer 7 — Performance Review (daily)

Read `memory/trades.jsonl`. Compute: win rate, avg PnL, Sharpe (approx), max single-trade loss, streak stats, sentiment-driven vs pure-technical trade comparison. Write summary to `memory/perf-YYYY-MM-DD.md`.

### Layer 8 — Research Loop (weekly or on poor performance)

Search for recent papers using `web_search`:

- "crypto intraday momentum strategy"
- "sentiment analysis crypto trading arxiv"
- "futures portfolio risk management deep learning"
- "crypto market microstructure"
- "reinforcement learning trading arxiv"

Target sources: arXiv, SSRN, Journal of Financial Economics.
Summarize key findings in `references/research-log.md`.
If a finding improves signals or risk rules, update the relevant file with date + citation.

## binance-cli Quick Reference

```bash
# Account
binance-cli futures account

# Positions
binance-cli futures positions

# Place order (market)
binance-cli futures order --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01

# Place order with TP/SL
binance-cli futures order --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01 --takeProfit 95000 --stopLoss 88000

# Close position
binance-cli futures close-position --symbol BTCUSDT

# Cancel all orders
binance-cli futures cancel-all --symbol BTCUSDT

# Set leverage
binance-cli futures leverage --symbol BTCUSDT --leverage 5

# Klines
binance-cli futures klines --symbol BTCUSDT --interval 5m --limit 100
```

## Reference Files

- `references/watchlist.md`     — tracked symbols, blocklist, rotation rules
- `references/signals.md`       — technical signal definitions, indicator params, multi-TF logic
- `references/risk-rules.md`    — position sizing, drawdown limits, stop rules, Kelly formula
- `references/event-sources.md` — event-driven data sources, sentiment scoring rules
- `references/research-log.md`  — academic findings and applied changes

## Safety Rules (never override)

1. Never exceed 20% drawdown of starting session NAV — halt all new entries if breached
2. Never allocate more than 15% of NAV to a single position
3. Never hold more than 8 simultaneous positions
4. Never trade a symbol with < $5M 24h volume
5. Always set stop-loss at order entry — no naked positions
6. Log every trade — no silent executions
7. Never enter a symbol with an active negative event flag
