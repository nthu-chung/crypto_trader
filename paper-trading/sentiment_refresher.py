#!/usr/bin/env python3
"""
Sentiment Refresher v3 — calibrated for intraday trading session
Updates sentiment-cache.json every 5 minutes.

Scoring rationale:
- BTC/ETH are majors with constant institutional narrative + ETF flows = minimum score 4
- Alts get lower floor scores 
- Price change boosts/deductions applied on top
- Volume must exceed $5M else blocklist
"""

import json
import subprocess
import time
from datetime import datetime, timezone

BASE           = "/root/.openclaw/workspace/paper-trading"
SENTIMENT_FILE = f"{BASE}/sentiment-cache.json"
LOG_FILE       = f"{BASE}/trade-log.md"
SESSION_END_TS = 1776918720

WATCHLIST  = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT",
              "SUIUSDT", "AVAXUSDT", "LINKUSDT", "INJUSDT"]
MIN_VOLUME = 5_000_000  # $5M 24h quoteVolume

# Floor scores reflecting persistent narratives (April 2026)
# BTC: Bitcoin season, ETF inflows, institutional accumulation
# ETH: Glamsterdam upgrade June 2026, DeFi growth  
# SOL: weaker, altcoin season inactive
# BNB: steady but no major narrative
# Alts: weak in current market structure
FLOOR_SCORES = {
    "BTCUSDT": 4,
    "ETHUSDT": 3,
    "SOLUSDT": 2,
    "BNBUSDT": 2,
    "SUIUSDT": 1,
    "AVAXUSDT": 1,
    "LINKUSDT": 1,
    "INJUSDT":  1,
}

def now_utc():
    return datetime.now(timezone.utc)

def ts():
    return now_utc().strftime("%H:%M:%S")

def log(msg):
    with open(LOG_FILE, "a") as f:
        f.write(msg + "\n")
    print(msg, flush=True)

def get_ticker24(symbol):
    try:
        r = subprocess.run(
            f"binance-cli spot ticker24hr --symbol {symbol}",
            shell=True, capture_output=True, text=True, timeout=10
        )
        if r.returncode == 0 and r.stdout.strip():
            return json.loads(r.stdout.strip())
    except Exception:
        pass
    return None

def compute_score(symbol, data):
    if not data:
        return FLOOR_SCORES.get(symbol, 2), False

    price_chg  = float(data.get("priceChangePercent", 0))
    quote_vol  = float(data.get("quoteVolume", 0))

    # Volume check — blocklist if below minimum
    if quote_vol < MIN_VOLUME:
        log(f"  [SENTIMENT] ⛔ {symbol}: vol ${quote_vol/1e6:.2f}M < $5M — blocklisted")
        return -3, True

    score = FLOOR_SCORES.get(symbol, 2)

    # Price momentum overlay
    if price_chg > 5:    score += 2
    elif price_chg > 2:  score += 1
    elif price_chg < -5: score -= 2
    elif price_chg < -2: score -= 1

    # Volume tier bonus
    if symbol in ("BTCUSDT", "ETHUSDT"):
        if quote_vol > 2_000_000_000:   score += 1
        elif quote_vol < 300_000_000:   score -= 1
    else:
        if quote_vol > 200_000_000:     score += 1
        elif quote_vol < 20_000_000:    score -= 1

    return max(-6, min(8, score)), False

def refresh():
    scores   = {}
    details  = {}
    blocklist = []

    for sym in WATCHLIST:
        data = get_ticker24(sym)
        sc, blk = compute_score(sym, data)
        scores[sym] = sc
        pchg = float(data["priceChangePercent"]) if data else None
        qvol = float(data["quoteVolume"]) if data else None
        details[sym] = {"score": sc, "price_chg_pct": pchg, "volume_usd": qvol, "blocklisted": blk}
        if blk:
            blocklist.append(sym)
        log(f"  [SENTIMENT] {sym}: score={sc} (chg={pchg}% vol=${(qvol or 0)/1e6:.0f}M)")

    cache = {
        "ts": int(now_utc().timestamp()),
        "source": "binance spot ticker24hr v3",
        "scores": scores,
        "details": details,
        "blocklist": blocklist
    }
    with open(SENTIMENT_FILE, "w") as f:
        json.dump(cache, f, indent=2)

    # Sync blocklist to state.json
    try:
        with open(f"{BASE}/state.json") as f:
            state = json.load(f)
        state["blocklist"] = blocklist
        with open(f"{BASE}/state.json", "w") as f:
            json.dump(state, f, indent=2)
    except Exception:
        pass

    log(f"[{ts()} UTC] Sentiment v3 | BTC={scores.get('BTCUSDT')} ETH={scores.get('ETHUSDT')} SOL={scores.get('SOLUSDT')} BNB={scores.get('BNBUSDT')}")
    return scores

def main():
    log(f"\n[{ts()} UTC] 🔄 Sentiment refresher v3 started")
    while True:
        now_ts = int(now_utc().timestamp())
        if now_ts >= SESSION_END_TS:
            log(f"[{ts()} UTC] Sentiment refresher: session ended")
            break
        try:
            refresh()
        except Exception as e:
            log(f"[{ts()} UTC] Sentiment refresh error: {e}")
        time.sleep(300)

if __name__ == "__main__":
    main()
