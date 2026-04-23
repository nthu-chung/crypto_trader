# Risk Rules

## Portfolio-Level Limits

| Rule | Value |
|------|-------|
| Max drawdown from session start NAV | 20% |
| Max drawdown before halting new entries | 20% |
| Max single position size | 15% of NAV |
| Max simultaneous positions | 8 |
| Max altcoin exposure (combined) | 40% of NAV |
| Default leverage | 5x |
| Max leverage | 10x (high-conviction BTC/ETH only) |

## Drawdown Response Ladder

- DD 10–15%: reduce new position size by 50%
- DD 15–18%: close weakest position, no new entries until recovery to <15%
- DD >18%: close all positions, halt trading, alert user
- DD >20%: hard stop — do not trade until user manually resets NAV baseline

## Position Sizing — Volatility-Weighted Kelly

Step 1: Estimate win rate (W) and avg win/loss ratio (R) from last 20 trades in trades.jsonl.
If fewer than 20 trades, use defaults: W=0.50, R=1.5.

Step 2: Kelly fraction = W − (1−W)/R

Step 3: Use half-Kelly = Kelly/2 (conservative)

Step 4: Volatility adjustment — scale by (median_ATR% / current_ATR%). High volatility = smaller size.

Step 5: Cap at 15% NAV regardless.

## Stop-Loss Rules

- Every position must have a stop-loss set at entry. No exceptions.
- Hard stop: 1.0x ATR(14) on 15m from entry price
- Maximum stop distance: 3% from entry (absolute cap)
- If ATR-based stop > 3%, reduce position size proportionally instead of widening stop

## Leverage Rules

- Default: 5x for all symbols
- Increase to 10x only: BTC or ETH + signal score ≥ 8 + low funding rate
- Decrease to 3x: altcoins with score 5–6, or if portfolio DD > 10%
- Always set leverage before placing order via: `binance-cli futures leverage`

## Risk Per Trade

Target: risk ≤ 1% of NAV per trade (stop-loss distance × position size ≤ 1% NAV).
Maximum: 2% NAV per trade (only high-conviction, BTC/ETH).

## Version History

| Date | Change | Source |
|------|--------|--------|
| Initial | Kelly + volatility-weighted sizing, drawdown ladder | Design |
