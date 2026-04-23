# Signal Definitions

## Overview

Technical signals form Layer 2 of the trading workflow. Only symbols that passed Layer 1 (Sentiment Score >= 4) reach this stage.

## Multi-Timeframe Alignment Rule

A signal is valid only when 1m, 5m, and 15m all agree on direction.
1h used for bias filter only.

## LONG Signal Conditions

Each condition met = +1 to Technical Score (max 10):

1. EMA20 > EMA50 on 5m
2. Price above VWAP on 15m
3. RSI(14) on 5m between 45–70 (momentum, not overbought)
4. MACD histogram positive and rising on 15m
5. Volume on last 3 candles (5m) > 1.5x 20-period average volume
6. 1h bias: price above EMA200
7. 1m: price reclaimed EMA20 after a pullback (entry timing)
8. No bearish divergence on RSI 15m
9. Funding rate positive but < 0.05% (longs paying, but not extreme)
10. Sentiment Score >= 6 (bonus confirmation from Layer 1)

## SHORT Signal Conditions

Each condition met = +1 to Technical Score (max 10):

1. EMA20 < EMA50 on 5m
2. Price below VWAP on 15m
3. RSI(14) on 5m between 30–55
4. MACD histogram negative and falling on 15m
5. Volume on last 3 candles (5m) > 1.5x 20-period average volume
6. 1h bias: price below EMA200
7. 1m: price rejected EMA20 after a bounce (entry timing)
8. No bullish divergence on RSI 15m
9. Funding rate negative but > -0.05%
10. Sentiment Score >= 6 (bonus confirmation from Layer 1)

## Combined Score Threshold

Combined Score = Sentiment Score (Layer 1) + Technical Score (Layer 2)

- Min to enter: Combined Score >= 9
- Preferred: Combined Score >= 12 for altcoins
- Max possible: 18 (8 sentiment + 10 technical)

## Indicator Parameters

| Indicator | Period  | Timeframes  |
|-----------|---------|-------------|
| EMA fast  | 20      | 1m, 5m, 15m |
| EMA slow  | 50      | 5m, 15m     |
| EMA trend | 200     | 1h          |
| RSI       | 14      | 5m, 15m     |
| MACD      | 12/26/9 | 15m         |
| VWAP      | session | 15m         |
| Volume MA | 20      | 5m          |
| ATR       | 14      | 15m         |

## Funding Rate Filter

Skip trade if funding rate > 0.1% per 8h against trade direction.
Funding rate "against" = you are paying funding, not receiving it.

## Exit Signals

- Take-profit: 1.5x ATR(14) from entry on 15m
- Stop-loss: 1.0x ATR(14) from entry on 15m (hard)
- Trailing stop: activate after +1% unrealized gain, trail 0.5x ATR
- Signal reversal: exit if opposite Technical Score >= 6 fires
- Sentiment exit: exit if Sentiment Score for symbol drops <= 0 (see event-sources.md)
- Time stop: close if position held > 4h with unrealized PnL < 0

## Version History

| Date | Change | Source |
|------|--------|--------|
| Initial | EMA+RSI+MACD+VWAP multi-TF system | Design |
| v2 | Added Combined Score with sentiment layer, event-driven exit | Event-driven redesign |
