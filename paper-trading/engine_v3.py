#!/usr/bin/env python3
"""
Crypto Trader Pro — Paper Trading Engine v3
- Futures simulation (5x leverage, long/short)
- Dynamic candidate list from sentiment_refresher_v4
- Combined Score threshold lowered to 8
- Slippage simulation 0.05% per side
- Funding rate check (simulated)
- TP = 2x ATR, SL = 1x ATR (wider than v2)
"""

import json
import subprocess
import time
import math
import os
import urllib.request
from datetime import datetime, timezone

# ── Config ─────────────────────────────────────────────────────────────────────
BASE          = "/root/.openclaw/workspace/paper-trading"
STATE_FILE    = f"{BASE}/state.json"
LOG_FILE      = f"{BASE}/trade-log.md"
TRADES_FILE   = f"{BASE}/trades.jsonl"
FINAL_REPORT  = f"{BASE}/final-report.md"
SENTIMENT_FILE= f"{BASE}/sentiment-cache.json"

INITIAL_NAV        = 10000.0
LEVERAGE           = 5          # default futures leverage
SLIPPAGE_PCT       = 0.0005     # 0.05% per side
COMBINED_THRESHOLD = 8          # lowered from 9
MAX_POSITIONS      = 8
MAX_HOLD_HOURS     = 4
CYCLE_SECONDS      = 30

MAJOR = {"BTCUSDT", "ETHUSDT"}

def now_utc():
    return datetime.now(timezone.utc)

def ts_str():
    return now_utc().strftime("%H:%M:%S")

def log(msg):
    with open(LOG_FILE, "a") as f:
        f.write(msg + "\n")
    print(msg, flush=True)

def load_state():
    with open(STATE_FILE) as f:
        return json.load(f)

def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2, default=str)

def append_trade(trade_dict):
    with open(TRADES_FILE, "a") as f:
        f.write(json.dumps(trade_dict) + "\n")

def run_cli(cmd, timeout=15):
    try:
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        if result.returncode == 0 and result.stdout.strip():
            return json.loads(result.stdout.strip())
        return None
    except Exception:
        return None

# ── Market Data ───────────────────────────────────────────────────────────────

def get_price(symbol):
    data = run_cli(f"binance-cli spot ticker-price --symbol {symbol}")
    if data and "price" in data:
        return float(data["price"])
    return None

def get_klines(symbol, interval="5m", limit=50):
    return run_cli(f"binance-cli spot klines --symbol {symbol} --interval {interval} --limit {limit}")

def get_futures_funding_rate(symbol):
    """Get funding rate from futures. Returns 0.0 on failure."""
    data = run_cli(f"binance-cli futures funding-rate --symbol {symbol} --limit 1")
    if data and isinstance(data, list) and len(data) > 0:
        return float(data[0].get("fundingRate", 0))
    return 0.0  # neutral fallback

# ── Technical Analysis ────────────────────────────────────────────────────────

def compute_ema(prices, period):
    if len(prices) < period:
        return prices[-1] if prices else None
    k = 2.0 / (period + 1)
    ema = sum(prices[:period]) / period
    for p in prices[period:]:
        ema = p * k + ema * (1 - k)
    return ema

def compute_rsi(prices, period=14):
    if len(prices) < period + 1:
        return 50.0
    gains, losses = [], []
    for i in range(1, len(prices)):
        d = prices[i] - prices[i-1]
        gains.append(max(d, 0))
        losses.append(max(-d, 0))
    g  = gains[-period:]
    l_ = losses[-period:]
    avg_gain = sum(g) / period
    avg_loss = sum(l_) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

def compute_macd(prices):
    if len(prices) < 26:
        return 0.0
    ema12 = compute_ema(prices, 12)
    ema26 = compute_ema(prices, 26)
    if ema12 is None or ema26 is None:
        return 0.0
    return ema12 - ema26

def compute_atr(klines, period=14):
    if not klines or len(klines) < period + 1:
        return None
    trs = []
    for i in range(1, len(klines)):
        high  = float(klines[i][2])
        low   = float(klines[i][3])
        pclose= float(klines[i-1][4])
        tr = max(high - low, abs(high - pclose), abs(low - pclose))
        trs.append(tr)
    return sum(trs[-period:]) / period if trs else None

def compute_vwap(klines):
    if not klines:
        return None
    num = sum(float(k[5]) * (float(k[2]) + float(k[3]) + float(k[4])) / 3 for k in klines)
    den = sum(float(k[5]) for k in klines)
    return num / den if den > 0 else None

def analyze_symbol(symbol, sentiment_score):
    """
    Returns (tech_score, side, entry_price, atr, reasoning_str)
    Simulates futures entry with slippage.
    """
    k5  = get_klines(symbol, "5m",  50)
    k15 = get_klines(symbol, "15m", 50)

    if not k5  or len(k5)  < 26:
        return 0, None, None, None, "Insufficient 5m klines"
    if not k15 or len(k15) < 26:
        return 0, None, None, None, "Insufficient 15m klines"

    c5   = [float(k[4]) for k in k5]
    c15  = [float(k[4]) for k in k15]
    vol5 = [float(k[5]) for k in k5]

    raw_entry = c5[-1]

    ema20_5  = compute_ema(c5, 20)
    ema50_5  = compute_ema(c5, 50) if len(c5) >= 50 else compute_ema(c5, len(c5)//2)
    rsi_5    = compute_rsi(c5, 14)
    macd_15  = compute_macd(c15)
    vwap_15  = compute_vwap(k15)
    atr_15   = compute_atr(k15, 14)

    vol_avg    = sum(vol5[-20:]) / 20 if len(vol5) >= 20 else (sum(vol5) / len(vol5))
    recent_vol = sum(vol5[-3:]) / 3
    vol_ratio  = recent_vol / vol_avg if vol_avg > 0 else 1.0

    signals_long  = []
    signals_short = []

    # LONG signals
    if ema20_5 and ema50_5 and ema20_5 > ema50_5:
        signals_long.append("EMA20>EMA50")
    if vwap_15 and raw_entry > vwap_15:
        signals_long.append("Above_VWAP")
    if 45 <= rsi_5 <= 70:
        signals_long.append(f"RSI_bull({rsi_5:.0f})")
    if macd_15 > 0:
        signals_long.append("MACD+")
    if vol_ratio >= 1.5:
        signals_long.append(f"VolSpike({vol_ratio:.1f}x)")
    if sentiment_score >= 6:
        signals_long.append("SentBonus")

    # SHORT signals
    if ema20_5 and ema50_5 and ema20_5 < ema50_5:
        signals_short.append("EMA20<EMA50")
    if vwap_15 and raw_entry < vwap_15:
        signals_short.append("Below_VWAP")
    if 30 <= rsi_5 <= 55:
        signals_short.append(f"RSI_bear({rsi_5:.0f})")
    if macd_15 < 0:
        signals_short.append("MACD-")
    if vol_ratio >= 1.5:
        signals_short.append(f"VolSpike({vol_ratio:.1f}x)")
    if sentiment_score >= 6:
        signals_short.append("SentBonus")

    ls = len(signals_long)
    ss = len(signals_short)

    if ls > ss and ls >= 3:
        # Apply slippage: LONG buys slightly higher
        entry_with_slip = raw_entry * (1 + SLIPPAGE_PCT)
        return ls, "LONG",  entry_with_slip, atr_15, "LONG:[" + ",".join(signals_long) + "]"
    elif ss > ls and ss >= 3:
        # Apply slippage: SHORT sells slightly lower
        entry_with_slip = raw_entry * (1 - SLIPPAGE_PCT)
        return ss, "SHORT", entry_with_slip, atr_15, "SHORT:[" + ",".join(signals_short) + "]"
    else:
        return max(ls, ss), None, raw_entry, atr_15, f"NoSignal(L{ls}/S{ss})"

# ── Sentiment ─────────────────────────────────────────────────────────────────

def load_sentiment():
    """Load sentiment scores from v4 refresher. Max age 15 min."""
    if os.path.exists(SENTIMENT_FILE):
        try:
            with open(SENTIMENT_FILE) as f:
                data = json.load(f)
            age = now_utc().timestamp() - data.get("ts", 0)
            if age < 900:
                return data.get("scores", {}), data.get("blocklist", [])
        except Exception:
            pass
    # Fallback: base watchlist with floor scores
    return {"BTCUSDT": 4, "ETHUSDT": 3, "SOLUSDT": 2, "BNBUSDT": 2}, []

# ── Position Sizing (Futures-aware) ──────────────────────────────────────────

def size_position(nav, atr, entry_price, closed_trades, dd, leverage=LEVERAGE):
    """
    Returns notional USD size (before leverage).
    Leverage is accounted in PnL calculation, not in margin held.
    """
    size_scale = 1.0
    if dd > 0.10:
        size_scale = 0.5

    if len(closed_trades) < 20:
        w, r = 0.50, 1.5
    else:
        wins  = [t for t in closed_trades if (t.get("pnl") or 0) > 0]
        w     = len(wins) / len(closed_trades)
        avg_w = sum(t["pnl"] for t in wins) / max(len(wins), 1)
        lsses = [t for t in closed_trades if (t.get("pnl") or 0) <= 0]
        avg_l = abs(sum(t["pnl"] for t in lsses) / max(len(lsses), 1))
        r     = avg_w / avg_l if avg_l > 0 else 1.5

    kelly   = w - (1 - w) / r
    half_k  = max(0.02, kelly / 2)

    if atr and entry_price and entry_price > 0:
        atr_pct  = atr / entry_price
        if atr_pct > 0:
            vol_scale = min(1.0, 0.01 / atr_pct)
            half_k   *= vol_scale

    # Risk per trade = 1% NAV, position notional = risk / (SL% / leverage)
    # Simplified: use half-Kelly fraction × NAV × leverage for notional
    fraction = min(half_k * size_scale, 0.10)
    notional = nav * fraction * leverage
    return notional

# ── PnL with leverage ────────────────────────────────────────────────────────

def calc_pnl(side, entry, cur_price, notional_usd):
    """
    Leveraged PnL: notional tracks the full leveraged position.
    pnl_usd = direction × (price_change / entry) × notional
    """
    if side == "LONG":
        pnl_pct = (cur_price - entry) / entry
    else:
        pnl_pct = (entry - cur_price) / entry
    return pnl_pct * notional_usd, pnl_pct

# ── Main Trading Cycle ────────────────────────────────────────────────────────

def run_cycle(cycle_num, session_start):
    state     = load_state()
    status    = state.get("status", "running")

    if status in ("stopped", "completed", "error"):
        return False

    nav       = state["current_nav"]
    peak      = state["peak_nav"]
    dd        = state["drawdown"]
    positions = state["open_positions"]
    closed    = state["closed_trades"]
    blocklist = state.get("blocklist", [])

    log(f"\n{'='*65}")
    log(f"[{ts_str()} UTC] Cycle {cycle_num} | NAV: ${nav:.2f} | DD: {dd*100:.2f}% | Open: {len(positions)}")

    # Load sentiment (dynamic candidates from v4 refresher)
    sentiment, fresh_blocklist = load_sentiment()
    # Merge blocklists
    blocklist = list(set(blocklist + fresh_blocklist))
    state["blocklist"] = blocklist

    log(f"  Sentiment candidates: {len(sentiment)} symbols | Top3: {list(sentiment.items())[:3]}")

    # ── Exit Checks ───────────────────────────────────────────────────────────
    still_open = []
    for pos in positions:
        sym      = pos["symbol"]
        side     = pos["side"]
        entry    = pos["entry_price"]
        tp       = pos["tp"]
        sl       = pos["sl"]
        notional = pos["notional_usd"]

        cur_price = get_price(sym)
        if cur_price is None:
            cur_price = entry
            log(f"  ⚠ {sym}: price fetch failed")

        pnl_usd, pnl_pct = calc_pnl(side, entry, cur_price, notional)

        exit_reason = None

        if side == "LONG":
            if cur_price >= tp:
                exit_reason = f"TP hit @ {cur_price:.4f}"
            elif cur_price <= sl:
                exit_reason = f"SL hit @ {cur_price:.4f}"
        else:
            if cur_price <= tp:
                exit_reason = f"TP hit @ {cur_price:.4f}"
            elif cur_price >= sl:
                exit_reason = f"SL hit @ {cur_price:.4f}"

        # Time stop
        if not exit_reason and pos.get("opened_at"):
            try:
                open_dt = datetime.fromisoformat(pos["opened_at"])
                held_h  = (now_utc() - open_dt).total_seconds() / 3600
                if held_h > MAX_HOLD_HOURS and pnl_usd < 0:
                    exit_reason = f"TimeStop({MAX_HOLD_HOURS}h) PnL=${pnl_usd:.2f}"
            except Exception:
                pass

        # Event-driven exit
        if not exit_reason and sentiment.get(sym, 3) <= 0:
            exit_reason = f"EventExit: sentiment={sentiment.get(sym)}"

        if exit_reason:
            # Apply exit slippage
            if side == "LONG":
                exit_price = cur_price * (1 - SLIPPAGE_PCT)
            else:
                exit_price = cur_price * (1 + SLIPPAGE_PCT)
            pnl_usd, pnl_pct = calc_pnl(side, entry, exit_price, notional)

            trade_record = {
                "ts": now_utc().isoformat(),
                "symbol": sym, "side": side,
                "entry": entry, "exit": exit_price,
                "notional_usd": notional,
                "leverage": LEVERAGE,
                "pnl": round(pnl_usd, 4),
                "pnl_pct": round(pnl_pct * 100, 4),
                "reason_close": exit_reason
            }
            append_trade(trade_record)
            closed.append(trade_record)
            state["total_trades"] = state.get("total_trades", 0) + 1
            log(f"  EXIT  {sym} {side}: {exit_reason} | PnL=${pnl_usd:+.2f} ({pnl_pct*100:+.2f}%) [notional=${notional:.0f} @{LEVERAGE}x]")
        else:
            pos["current_price"] = cur_price
            still_open.append(pos)
            log(f"  HOLD  {sym} {side}: cur={cur_price:.4f} entry={entry:.4f} PnL=${pnl_usd:+.2f} [notional=${notional:.0f} @{LEVERAGE}x]")

    state["open_positions"] = still_open
    state["closed_trades"]  = closed

    # ── Update NAV ────────────────────────────────────────────────────────────
    closed_pnl = sum((t.get("pnl") or 0) for t in closed)
    # Add unrealized PnL from open positions
    unrealized = 0.0
    for pos in still_open:
        cur = pos.get("current_price", pos["entry_price"])
        p, _ = calc_pnl(pos["side"], pos["entry_price"], cur, pos["notional_usd"])
        unrealized += p

    nav = INITIAL_NAV + closed_pnl + unrealized
    state["current_nav"]       = round(nav, 4)
    state["closed_trades_pnl"] = round(closed_pnl, 4)
    state["unrealized_pnl"]    = round(unrealized, 4)

    if nav > peak:
        peak = nav
        state["peak_nav"] = round(peak, 4)

    dd = (peak - nav) / peak if peak > 0 else 0.0
    state["drawdown"] = round(dd, 6)

    # Drawdown ladder
    if dd > 0.20:
        state["status"] = "stopped"
        log(f"  ⛔ STOPPED: DD {dd*100:.1f}% > 20% — halting all trading")
        save_state(state)
        return False
    elif dd > 0.18:
        log(f"  🔴 HALTED: DD {dd*100:.1f}% > 18%")
        state["status"] = "halted"
        save_state(state)
        return True

    if state.get("status") == "halted" and dd <= 0.15:
        state["status"] = "running"
        log(f"  ✅ Recovered: DD {dd*100:.1f}% <= 15%")

    # ── Entry Decisions ───────────────────────────────────────────────────────
    candidates = []
    if state.get("status") != "halted" and len(still_open) < MAX_POSITIONS:
        open_syms = {p["symbol"] for p in still_open}
        candidates = [
            (sym, sc) for sym, sc in sentiment.items()
            if sc >= 4 and sym not in open_syms and sym not in blocklist
        ]
        candidates.sort(key=lambda x: -x[1])

        for sym, sent_sc in candidates:
            if len(still_open) >= MAX_POSITIONS:
                break

            log(f"  Scanning {sym} (sentiment={sent_sc})...")

            # Funding rate check
            funding = get_futures_funding_rate(sym)
            log(f"    Funding rate: {funding:.4f}")

            tech_sc, side, entry_price, atr, reasoning = analyze_symbol(sym, sent_sc)
            combined = sent_sc + tech_sc
            log(f"    Tech={tech_sc} Combined={combined} Side={side} | {reasoning}")

            # Skip if funding strongly against direction
            if side == "LONG"  and funding >  0.001:
                log(f"    ⚠ Skip: funding {funding:.4f} > 0.001 against LONG")
                continue
            if side == "SHORT" and funding < -0.001:
                log(f"    ⚠ Skip: funding {funding:.4f} < -0.001 against SHORT")
                continue

            if combined >= COMBINED_THRESHOLD and side and entry_price:
                # Altcoin exposure cap
                if sym not in MAJOR:
                    alt_exp = sum(p["notional_usd"] / LEVERAGE for p in still_open if p["symbol"] not in MAJOR)
                    if alt_exp >= nav * 0.40:
                        log(f"    ⚠ Altcoin exposure cap — skip {sym}")
                        continue

                notional = size_position(nav, atr, entry_price, closed, dd, LEVERAGE)
                if notional < 50 * LEVERAGE:
                    log(f"    ⚠ Notional too small (${notional:.0f}) — skip")
                    continue

                if atr is None:
                    atr = entry_price * 0.005
                atr_capped = min(atr, entry_price * 0.03)

                # TP = 2x ATR, SL = 1x ATR (wider than v2 for leveraged trades)
                if side == "LONG":
                    tp_price = entry_price + 2.0 * atr_capped
                    sl_price = entry_price - 1.0 * atr_capped
                else:
                    tp_price = entry_price - 2.0 * atr_capped
                    sl_price = entry_price + 1.0 * atr_capped

                position = {
                    "symbol": sym,
                    "side": side,
                    "entry_price": round(entry_price, 6),
                    "current_price": entry_price,
                    "notional_usd": round(notional, 4),
                    "leverage": LEVERAGE,
                    "tp": round(tp_price, 6),
                    "sl": round(sl_price, 6),
                    "atr": round(atr_capped, 6),
                    "sentiment_score": sent_sc,
                    "technical_score": tech_sc,
                    "combined_score": combined,
                    "opened_at": now_utc().isoformat(),
                    "reason_open": reasoning
                }
                still_open.append(position)
                state["open_positions"] = still_open

                open_record = {
                    "ts": now_utc().isoformat(), "event": "OPEN",
                    "symbol": sym, "side": side,
                    "entry": entry_price, "exit": None,
                    "notional_usd": round(notional, 4),
                    "leverage": LEVERAGE,
                    "pnl": None, "tp": round(tp_price, 6), "sl": round(sl_price, 6),
                    "sentiment_score": sent_sc, "technical_score": tech_sc,
                    "combined_score": combined, "reason_open": reasoning
                }
                append_trade(open_record)
                log(f"    ✅ ENTER {sym} {side} @ {entry_price:.4f} | notional=${notional:.0f} ({LEVERAGE}x leverage)")
                log(f"       TP={tp_price:.4f}  SL={sl_price:.4f}  ATR={atr_capped:.4f}")
                log(f"       Reasoning: {reasoning}")

    state["cycle"] = cycle_num
    if state.get("status") not in ("halted",):
        state["status"] = "running"

    save_state(state)

    log(f"[{ts_str()} UTC] Cycle {cycle_num} END | NAV: ${nav:.2f} (unreal=${unrealized:+.2f}) | DD: {dd*100:.2f}% | Open: {len(still_open)}")
    thought = f"Scanned {len(candidates)} candidates" if candidates else "Monitoring positions"
    log(f"  Thought: {thought}.")

    return True

# ── Final Report ──────────────────────────────────────────────────────────────

def write_final_report(state, session_start, session_end_label):
    closed = state["closed_trades"]
    nav    = state["current_nav"]
    dd     = state.get("drawdown", 0)
    cycle  = state.get("cycle", 0)

    wins   = [t for t in closed if (t.get("pnl") or 0) > 0]
    losses = [t for t in closed if (t.get("pnl") or 0) <= 0]
    total_pnl = sum((t.get("pnl") or 0) for t in closed)
    win_rate  = len(wins) / len(closed) * 100 if closed else 0

    best  = max(closed, key=lambda t: t.get("pnl") or 0) if closed else None
    worst = min(closed, key=lambda t: t.get("pnl") or 0) if closed else None

    start_str = session_start.strftime("%Y-%m-%d %H:%M")

    report = f"""# Final Paper Trading Report
## Session: {start_str} – {session_end_label} UTC

### Performance Summary

| Metric | Value |
|--------|-------|
| Initial NAV | $10,000.00 |
| Final NAV | ${nav:.2f} |
| Total PnL (realised) | ${total_pnl:+.2f} |
| Return | {(total_pnl / 10000) * 100:+.2f}% |
| Max Drawdown | {dd*100:.2f}% |
| Leverage Used | {LEVERAGE}x (futures simulation) |
| Combined Score Threshold | {COMBINED_THRESHOLD} |
| Slippage Simulated | {SLIPPAGE_PCT*100:.2f}% per side |
| Total Cycles Run | {cycle} |
| Closed Trades | {len(closed)} |
| Win Rate | {win_rate:.1f}% |
| Wins / Losses | {len(wins)} / {len(losses)} |

### Best Trade
```json
{json.dumps(best, indent=2) if best else "None"}
```

### Worst Trade
```json
{json.dumps(worst, indent=2) if worst else "None"}
```

### All Closed Trades
```json
{json.dumps(closed, indent=2)}
```

### Open Positions at Session End
```json
{json.dumps(state.get("open_positions", []), indent=2)}
```

### Engine v3 Changes vs v2
1. Futures simulation with {LEVERAGE}x leverage (PnL multiplied accordingly)
2. Dynamic candidate list from Binance Web3 Social Hype + Smart Money + Topic Rush APIs
3. Combined Score threshold lowered from 9 → {COMBINED_THRESHOLD}
4. Slippage: {SLIPPAGE_PCT*100:.2f}% applied at entry and exit
5. TP widened to 2x ATR (was 1.5x) to capture larger moves
6. Both LONG and SHORT signals supported
7. Funding rate filter active (skip if > 0.1% against direction)
"""
    with open(FINAL_REPORT, "w") as f:
        f.write(report)
    log(f"\n📊 Final report written to {FINAL_REPORT}")

# ── Entry Point ───────────────────────────────────────────────────────────────

def main():
    # Determine session window
    session_start = now_utc().replace(second=0, microsecond=0)
    session_end_ts = session_start.timestamp() + 4 * 3600  # 4-hour session
    session_end_label = datetime.fromtimestamp(session_end_ts, tz=timezone.utc).strftime("%H:%M")

    log(f"\n🚀 Paper Trading Engine v3 started at {ts_str()} UTC")
    log(f"   Session: {session_start.strftime('%H:%M')} → {session_end_label} UTC (4 hours)")
    log(f"   Leverage: {LEVERAGE}x | Combined threshold: {COMBINED_THRESHOLD} | Slippage: {SLIPPAGE_PCT*100:.2f}%")
    log(f"   Initial NAV: $10,000 | Dynamic candidates from Sentiment v4\n")

    # Init or reset state
    state = {
        "session_start": session_start.isoformat(),
        "session_end": datetime.fromtimestamp(session_end_ts, tz=timezone.utc).isoformat(),
        "initial_nav": INITIAL_NAV,
        "current_nav": INITIAL_NAV,
        "peak_nav": INITIAL_NAV,
        "drawdown": 0.0,
        "unrealized_pnl": 0.0,
        "status": "running",
        "cycle": 0,
        "total_trades": 0,
        "closed_trades_pnl": 0.0,
        "open_positions": [],
        "closed_trades": [],
        "blocklist": []
    }
    save_state(state)

    # Reset trade log and trades file
    with open(LOG_FILE, "a") as f:
        f.write(f"\n\n{'#'*70}\n")
        f.write(f"# NEW SESSION v3 — {session_start.strftime('%Y-%m-%d %H:%M')} UTC\n")
        f.write(f"{'#'*70}\n\n")
    open(TRADES_FILE, "w").close()

    cycle = 1
    consecutive_failures = 0

    while True:
        elapsed = now_utc().timestamp() - session_start.timestamp()
        if elapsed >= 4 * 3600:
            log(f"\n⏰ Session complete at {ts_str()} UTC after {cycle-1} cycles")
            state = load_state()
            state["status"] = "completed"
            save_state(state)
            write_final_report(state, session_start, session_end_label)
            break

        try:
            should_continue = run_cycle(cycle, session_start)
            consecutive_failures = 0
            if not should_continue:
                state = load_state()
                write_final_report(state, session_start, session_end_label)
                break

        except Exception as e:
            consecutive_failures += 1
            err_msg = f"[{ts_str()} UTC] ⚠ CYCLE {cycle} ERROR: {type(e).__name__}: {e}"
            log(err_msg)
            if consecutive_failures >= 3:
                log(f"[{ts_str()} UTC] CIRCUIT BREAK — 3 consecutive failures")
                consecutive_failures = 0

        cycle += 1
        time.sleep(CYCLE_SECONDS)

    log(f"\n✅ Paper trading session ended. Files: {BASE}/")

if __name__ == "__main__":
    main()
