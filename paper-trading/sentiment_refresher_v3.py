#!/usr/bin/env python3
"""
Sentiment Refresher v4 — Real Dynamic Candidate Selection
Calls Binance Web3 APIs:
  - Social Hype Leaderboard (BSC + Solana)
  - Smart Money Inflow Rank (BSC + Solana)
  - Topic Rush / meme-rush (BSC + Solana)
  - Trending Token Rank (BSC + Solana)
Updates sentiment-cache.json every 5 minutes.
"""

import json
import subprocess
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone

BASE           = "/root/.openclaw/workspace/paper-trading"
SENTIMENT_FILE = f"{BASE}/sentiment-cache.json"
LOG_FILE       = f"{BASE}/trade-log.md"

# Session end — will be set dynamically from state.json
WATCHLIST_BASE = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
MIN_VOLUME     = 5_000_000
MAX_CANDIDATES = 20

HEADERS = {
    "Content-Type": "application/json",
    "Accept-Encoding": "identity",
    "User-Agent": "binance-web3/2.1 (Skill)"
}

def now_utc():
    return datetime.now(timezone.utc)

def ts():
    return now_utc().strftime("%H:%M:%S")

def log(msg):
    with open(LOG_FILE, "a") as f:
        f.write(msg + "\n")
    print(msg, flush=True)

# ── HTTP helpers ───────────────────────────────────────────────────────────────

def http_get(url, timeout=10):
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())
    except Exception as e:
        log(f"  [HTTP GET] {url[:80]} => {e}")
        return None

def http_post(url, body, timeout=10):
    try:
        data = json.dumps(body).encode()
        req = urllib.request.Request(url, data=data, headers=HEADERS, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())
    except Exception as e:
        log(f"  [HTTP POST] {url[:80]} => {e}")
        return None

def binance_cli(cmd, timeout=12):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        if r.returncode == 0 and r.stdout.strip():
            return json.loads(r.stdout.strip())
    except Exception:
        pass
    return None

# ── Source 1: Trending Tokens ──────────────────────────────────────────────────

def fetch_trending(chain_id):
    url  = "https://web3.binance.com/bapi/defi/v1/public/wallet-direct/buw/wallet/market/token/pulse/unified/rank/list/ai"
    body = {"rankType": 10, "chainId": chain_id, "period": 50, "sortBy": 70, "orderAsc": False, "page": 1, "size": 20}
    resp = http_post(url, body)
    if resp and resp.get("code") == "000000":
        return resp.get("data", {}).get("tokens", [])
    return []

# ── Source 2: Social Hype Leaderboard ─────────────────────────────────────────

def fetch_social_hype(chain_id):
    url  = (f"https://web3.binance.com/bapi/defi/v1/public/wallet-direct/buw/wallet/market/"
            f"token/pulse/social/hype/rank/leaderboard/ai"
            f"?chainId={chain_id}&sentiment=All&socialLanguage=ALL&targetLanguage=en&timeRange=1")
    resp = http_get(url)
    if resp and resp.get("code") == "000000":
        return resp.get("data", {}).get("leaderBoardList", [])
    return []

# ── Source 3: Smart Money Inflow ───────────────────────────────────────────────

def fetch_smart_money(chain_id):
    url  = "https://web3.binance.com/bapi/defi/v1/public/wallet-direct/tracker/wallet/token/inflow/rank/query/ai"
    body = {"chainId": chain_id, "period": "1h", "tagType": 2}
    resp = http_post(url, body)
    if resp and resp.get("code") == "000000":
        return resp.get("data", [])
    return []

# ── Source 4: Topic Rush ───────────────────────────────────────────────────────

def fetch_topic_rush(chain_id):
    # Latest hot topics
    url_latest = (f"https://web3.binance.com/bapi/defi/v2/public/wallet-direct/buw/wallet/market/"
                  f"token/social-rush/rank/list/ai?chainId={chain_id}&rankType=10&sort=20&asc=false")
    resp = http_get(url_latest)
    tokens = []
    if resp and resp.get("code") == "000000":
        for topic in resp.get("data", []):
            inflow = topic.get("topicNetInflow1h", 0) or 0
            for t in topic.get("tokenList", []):
                sym = t.get("symbol", "")
                if sym:
                    tokens.append({"symbol": sym, "inflow": inflow, "topic": topic.get("name", {}).get("topicNameEn", "")})
    return tokens

# ── Source 5: Meme Rank ────────────────────────────────────────────────────────

def fetch_meme_rank():
    url  = "https://web3.binance.com/bapi/defi/v1/public/wallet-direct/buw/wallet/market/token/pulse/exclusive/rank/list/ai?chainId=56"
    resp = http_get(url)
    if resp and resp.get("code") == "000000":
        return resp.get("data", {}).get("tokens", [])
    return []

# ── Sentiment Scoring ──────────────────────────────────────────────────────────

def score_candidates(
    trending_sol, trending_bsc,
    social_sol, social_bsc,
    smart_sol, smart_bsc,
    topics_sol, topics_bsc,
    meme_rank,
    ticker_map  # symbol -> {priceChangePercent, quoteVolume}
):
    scores     = {}
    signals    = {}
    blocklist  = []

    def ensure(sym):
        if sym not in scores:
            scores[sym]  = 0
            signals[sym] = []

    # Source 1: Trending (top 10 = +2, top 30 = +1)
    for i, t in enumerate(trending_sol + trending_bsc):
        sym = t.get("symbol", "").upper()
        if not sym:
            continue
        ensure(sym + "USDT")
        key = sym + "USDT"
        if i < 10:
            scores[key] += 2; signals[key].append("trending_top10")
        elif i < 30:
            scores[key] += 1; signals[key].append("trending_top30")

    # Source 2: Social Hype
    all_social = social_sol + social_bsc
    all_social.sort(key=lambda x: -(x.get("socialHypeInfo", {}).get("socialHype") or 0))
    for i, item in enumerate(all_social):
        sym = item.get("metaInfo", {}).get("symbol", "").upper()
        if not sym:
            continue
        key = sym + "USDT" if not sym.endswith("USDT") else sym
        ensure(key)
        if i < 10:
            scores[key] += 2; signals[key].append("hype_top10")
        sentiment = item.get("socialHypeInfo", {}).get("sentiment", "")
        if sentiment == "Positive":
            scores[key] += 1; signals[key].append("sentiment_positive")
        elif sentiment == "Negative":
            scores[key] -= 2; signals[key].append("sentiment_negative")

    # Source 3: Smart Money
    for item in smart_sol + smart_bsc:
        sym = item.get("tokenName", "").upper()
        if not sym:
            continue
        key = sym + "USDT" if not sym.endswith("USDT") else sym
        ensure(key)
        inflow = item.get("inflow", 0) or 0
        risk   = item.get("tokenRiskLevel", -1)
        rank_idx = (smart_sol + smart_bsc).index(item)
        if inflow > 0 and rank_idx < 10:
            scores[key] += 2; signals[key].append(f"smart_money_buy")
        elif inflow < 0:
            scores[key] -= 2; signals[key].append("smart_money_sell")
        if risk == 3:
            scores[key] -= 2; signals[key].append("high_risk")

    # Source 4: Topic Rush
    for item in topics_sol + topics_bsc:
        sym  = item.get("symbol", "").upper()
        if not sym:
            continue
        key = sym + "USDT" if not sym.endswith("USDT") else sym
        ensure(key)
        if (item.get("inflow") or 0) > 0:
            scores[key] += 2; signals[key].append(f"hot_topic:{item.get('topic','')[:20]}")

    # Source 5: Meme Rank
    for i, t in enumerate(meme_rank):
        sym = t.get("symbol", "").upper()
        if not sym:
            continue
        key = sym + "USDT" if not sym.endswith("USDT") else sym
        ensure(key)
        if i < 10:
            scores[key] += 2; signals[key].append("meme_top10")
        elif i < 30:
            scores[key] += 1; signals[key].append("meme_top30")

    # Always include base watchlist
    for sym in WATCHLIST_BASE:
        ensure(sym)
        # BTC/ETH persistent narrative floor
        if sym == "BTCUSDT":
            scores[sym] = max(scores[sym], 4)
            signals[sym].append("btc_narrative_floor")
        elif sym == "ETHUSDT":
            scores[sym] = max(scores[sym], 3)
            signals[sym].append("eth_narrative_floor")

    # Volume / price momentum overlay from spot ticker
    for sym in list(scores.keys()):
        ticker = ticker_map.get(sym)
        if ticker is None:
            # Not a spot pair → keep score but flag
            continue
        vol = float(ticker.get("quoteVolume", 0))
        chg = float(ticker.get("priceChangePercent", 0))

        if vol < MIN_VOLUME:
            log(f"  [BLOCKLIST] {sym} vol ${vol/1e6:.2f}M < $5M")
            blocklist.append(sym)
            continue

        if chg > 5:    scores[sym] += 2
        elif chg > 2:  scores[sym] += 1
        elif chg < -5: scores[sym] -= 2
        elif chg < -2: scores[sym] -= 1

    # Cap scores
    for sym in scores:
        scores[sym] = max(-6, min(8, scores[sym]))

    return scores, signals, blocklist

# ── Ticker batch fetch ─────────────────────────────────────────────────────────

def fetch_tickers(symbols):
    """Fetch 24hr ticker for a list of spot symbols."""
    ticker_map = {}
    for sym in symbols:
        data = binance_cli(f"binance-cli spot ticker24hr --symbol {sym}")
        if data:
            ticker_map[sym] = data
    return ticker_map

# ── Main refresh ───────────────────────────────────────────────────────────────

def refresh():
    log(f"\n[{ts()} UTC] 🔄 Sentiment Refresher v4 — Dynamic Candidate Scan")

    # Fetch all sources in parallel via sequential calls (safe)
    log("  Fetching Source 1: Trending...")
    trending_sol = fetch_trending("CT_501")
    trending_bsc = fetch_trending("56")
    log(f"  → {len(trending_sol)} SOL + {len(trending_bsc)} BSC trending tokens")

    log("  Fetching Source 2: Social Hype...")
    social_sol = fetch_social_hype("CT_501")
    social_bsc = fetch_social_hype("56")
    log(f"  → {len(social_sol)} SOL + {len(social_bsc)} BSC social tokens")

    log("  Fetching Source 3: Smart Money Inflow...")
    smart_sol = fetch_smart_money("CT_501")
    smart_bsc = fetch_smart_money("56")
    log(f"  → {len(smart_sol)} SOL + {len(smart_bsc)} BSC smart money tokens")

    log("  Fetching Source 4: Topic Rush...")
    topics_sol = fetch_topic_rush("CT_501")
    topics_bsc = fetch_topic_rush("56")
    log(f"  → {len(topics_sol)} SOL + {len(topics_bsc)} BSC topic tokens")

    log("  Fetching Source 5: Meme Rank...")
    meme_rank = fetch_meme_rank()
    log(f"  → {len(meme_rank)} meme tokens")

    # Collect all candidate symbols (only USDT pairs on CEX)
    all_syms = set(WATCHLIST_BASE)
    for t in trending_sol + trending_bsc:
        s = t.get("symbol", "").upper()
        if s: all_syms.add(s + "USDT")
    for item in social_sol + social_bsc:
        s = item.get("metaInfo", {}).get("symbol", "").upper()
        if s:
            key = s + "USDT" if not s.endswith("USDT") else s
            all_syms.add(key)
    for item in smart_sol + smart_bsc:
        s = item.get("tokenName", "").upper()
        if s:
            key = s + "USDT" if not s.endswith("USDT") else s
            all_syms.add(key)
    for item in topics_sol + topics_bsc:
        s = item.get("symbol", "").upper()
        if s:
            key = s + "USDT" if not s.endswith("USDT") else s
            all_syms.add(key)
    for t in meme_rank:
        s = t.get("symbol", "").upper()
        if s: all_syms.add(s + "USDT")

    log(f"  Total raw candidates: {len(all_syms)}")

    # Fetch spot tickers for known USDT pairs
    log(f"  Fetching spot tickers for {len(all_syms)} candidates...")
    ticker_map = fetch_tickers(all_syms)
    log(f"  → Got tickers for {len(ticker_map)} symbols")

    # Score
    scores, signals, blocklist = score_candidates(
        trending_sol, trending_bsc,
        social_sol, social_bsc,
        smart_sol, smart_bsc,
        topics_sol, topics_bsc,
        meme_rank,
        ticker_map
    )

    # Log top candidates
    top = sorted(scores.items(), key=lambda x: -x[1])[:MAX_CANDIDATES]
    log(f"\n  Top {len(top)} Candidates by Sentiment Score:")
    for sym, sc in top:
        sigs = ", ".join(signals.get(sym, []))
        log(f"    {sym}: {sc}  [{sigs}]")

    cache = {
        "ts": int(now_utc().timestamp()),
        "source": "binance-web3-v4-dynamic",
        "scores": dict(top),          # top 20 only passed to engine
        "signals": {sym: signals.get(sym, []) for sym, _ in top},
        "all_scores": scores,         # full map for debug
        "blocklist": blocklist
    }

    with open(SENTIMENT_FILE, "w") as f:
        json.dump(cache, f, indent=2)

    # Sync blocklist to state.json
    try:
        with open(f"{BASE}/state.json") as f:
            state = json.load(f)
        existing_bl = state.get("blocklist", [])
        merged_bl = list(set(existing_bl + blocklist))
        state["blocklist"] = merged_bl
        with open(f"{BASE}/state.json", "w") as f:
            json.dump(state, f, indent=2)
    except Exception:
        pass

    log(f"[{ts()} UTC] ✅ Sentiment v4 done | BTC={scores.get('BTCUSDT')} ETH={scores.get('ETHUSDT')} SOL={scores.get('SOLUSDT')} | Top: {top[0] if top else 'N/A'}")
    return scores


def main():
    log(f"\n[{ts()} UTC] 🔄 Sentiment Refresher v4 started")
    while True:
        try:
            # Check session end
            try:
                with open(f"{BASE}/state.json") as f:
                    state = json.load(f)
                if state.get("status") in ("completed", "stopped"):
                    log(f"[{ts()} UTC] Sentiment refresher: session ended")
                    break
            except Exception:
                pass

            refresh()
        except Exception as e:
            log(f"[{ts()} UTC] Sentiment refresh error: {e}")
        time.sleep(300)  # refresh every 5 min


if __name__ == "__main__":
    main()
