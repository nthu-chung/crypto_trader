# Event Sources & Sentiment Scoring

Defines all external data sources used in Layer 1 (Event-Driven Scan)
and the scoring rules for building the Sentiment Snapshot.

---

## Data Sources

### Source 1: crypto-market-rank — Trending Tokens

GET trending tokens ranked by volume/activity across chains.

```bash
# Trending tokens (Solana)
curl -X POST 'https://web3.binance.com/bapi/defi/v1/public/wallet-direct/buw/wallet/market/token/pulse/unified/rank/list/ai' \
-H 'Content-Type: application/json' \
-H 'Accept-Encoding: identity' \
-H 'User-Agent: binance-web3/2.1 (Skill)' \
-d '{"rankType":10,"chainId":"CT_501","period":50,"sortBy":70,"orderAsc":false,"page":1,"size":20}'

# Trending tokens (BSC)
curl -X POST 'https://web3.binance.com/bapi/defi/v1/public/wallet-direct/buw/wallet/market/token/pulse/unified/rank/list/ai' \
-H 'Content-Type: application/json' \
-H 'Accept-Encoding: identity' \
-H 'User-Agent: binance-web3/2.1 (Skill)' \
-d '{"rankType":10,"chainId":"56","period":50,"sortBy":70,"orderAsc":false,"page":1,"size":20}'
```

Extract from response: `data.tokens[].symbol`, `percentChange24h`, `volume24h`
Scoring: top 10 by volume = +2, top 30 = +1

---

### Source 2: crypto-market-rank — Social Hype Leaderboard

GET tokens with highest social buzz and sentiment.

```bash
# Social hype rank (BSC, 24h)
curl 'https://web3.binance.com/bapi/defi/v1/public/wallet-direct/buw/wallet/market/token/pulse/social/hype/rank/leaderboard/ai?chainId=56&sentiment=All&socialLanguage=ALL&targetLanguage=en&timeRange=1' \
-H 'Accept-Encoding: identity' \
-H 'User-Agent: binance-web3/2.1 (Skill)'

# Social hype rank (Solana, 24h)
curl 'https://web3.binance.com/bapi/defi/v1/public/wallet-direct/buw/wallet/market/token/pulse/social/hype/rank/leaderboard/ai?chainId=CT_501&sentiment=All&socialLanguage=ALL&targetLanguage=en&timeRange=1' \
-H 'Accept-Encoding: identity' \
-H 'User-Agent: binance-web3/2.1 (Skill)'
```

Extract from response: `data.leaderBoardList[].metaInfo.symbol`, `socialHypeInfo.socialHype`, `socialHypeInfo.sentiment`
Scoring: social hype rank top 10 = +2, positive sentiment = +1 bonus

---

### Source 3: crypto-market-rank — Smart Money Inflow Rank

GET tokens where smart money wallets are net buying.

```bash
# Smart money inflow (BSC, 1h window)
curl -X POST 'https://web3.binance.com/bapi/defi/v1/public/wallet-direct/tracker/wallet/token/inflow/rank/query/ai' \
-H 'Content-Type: application/json' \
-H 'Accept-Encoding: identity' \
-H 'User-Agent: binance-web3/2.1 (Skill)' \
-d '{"chainId":"56","period":"1h","tagType":2}'

# Smart money inflow (Solana, 1h window)
curl -X POST 'https://web3.binance.com/bapi/defi/v1/public/wallet-direct/tracker/wallet/token/inflow/rank/query/ai' \
-H 'Content-Type: application/json' \
-H 'Accept-Encoding: identity' \
-H 'User-Agent: binance-web3/2.1 (Skill)' \
-d '{"chainId":"CT_501","period":"1h","tagType":2}'
```

Extract from response: `data[].tokenName`, `data[].inflow` (positive = net buy, negative = net sell)
Scoring: inflow > 0 AND rank top 10 = +2; inflow < 0 = -2

---

### Source 4: meme-rush — Topic Rush (Hot Narratives)

GET AI-powered market hot topics with associated tokens.

```bash
# Latest hot topics (Solana)
curl 'https://web3.binance.com/bapi/defi/v2/public/wallet-direct/buw/wallet/market/token/social-rush/rank/list/ai?chainId=CT_501&rankType=10&sort=20&asc=false' \
-H 'Accept-Encoding: identity' \
-H 'User-Agent: binance-web3/1.1 (Skill)'

# Rising topics (BSC)
curl 'https://web3.binance.com/bapi/defi/v2/public/wallet-direct/buw/wallet/market/token/social-rush/rank/list/ai?chainId=56&rankType=20&sort=20&asc=false' \
-H 'Accept-Encoding: identity' \
-H 'User-Agent: binance-web3/1.1 (Skill)'
```

Extract from response: `data[].name.topicNameEn`, `data[].topicNetInflow1h`, `data[].tokenList[].symbol`
Scoring: token appears in hot topic with positive netInflow1h = +2

---

### Source 5: meme-rush — Meme Rank (BSC Pulse Top Memes)

GET top meme tokens ranked by breakout potential algorithm.

```bash
curl 'https://web3.binance.com/bapi/defi/v1/public/wallet-direct/buw/wallet/market/token/pulse/exclusive/rank/list/ai?chainId=56' \
-H 'Accept-Encoding: identity' \
-H 'User-Agent: binance-web3/1.1 (Skill)'
```

Extract from response: `data.tokens[].symbol`, `data.tokens[].rank`, `data.tokens[].score`, `data.tokens[].percentChange`
Scoring: rank top 10 = +2, rank top 30 = +1

---

### Source 6: web_search (News & Events)

Run only for symbols that already scored >= 3 from sources 1–5 (avoid excessive calls).

Query templates:
- "[SYMBOL] news today"
- "crypto hack exploit today"
- "crypto regulatory news today"
- "[SYMBOL] token unlock"

---

## Dynamic Watchlist Construction (per cycle)

Each Layer 1 cycle builds a fresh candidate list:

Step 1: Start with base watchlist (BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT)

Step 2: Fetch Sources 1–5, collect all returned symbols

Step 3: For each new symbol from Sources 1–5:
- Skip if on blocklist
- Skip if 24h volume < $5M (check via binance-cli spot ticker24hr or response data)
- Skip if token age < 30 days (launchTime check)
- Add to candidate list for this cycle

Step 4: Score all candidates using rules below

Step 5: Top 12 symbols by Sentiment Score proceed to Layer 2 (technical)
- This replaces the static watchlist approach
- Meme coins and narrative tokens are now included dynamically

---

## Sentiment Scoring Rules

Score range: -6 to +8. Proceed to Layer 2 only if score >= 4.

### Positive Signals

| Signal | Points |
|--------|--------|
| Trending rank top 10 (Source 1) | +2 |
| Trending rank top 30 (Source 1) | +1 |
| Social hype rank top 10 (Source 2) | +2 |
| Social hype sentiment = Positive (Source 2) | +1 |
| Smart money net BUY, inflow rank top 10 (Source 3) | +2 |
| Featured in hot topic with positive 1h inflow (Source 4) | +2 |
| Meme rank top 10 (Source 5) | +2 |
| Meme rank top 30 (Source 5) | +1 |
| Positive news (partnership, product launch, listing) | +1 |

Maximum positive score: +8 (cap)

### Negative Signals

| Signal | Points |
|--------|--------|
| Smart money net SELL (Source 3, inflow < 0) | -2 |
| Social hype sentiment = Negative (Source 2) | -2 |
| Negative news (hack, exploit, rug pull, SEC action) | -3 + blocklist 24h |
| Token unlock event within 48h | -1 |
| tokenRiskLevel = 3 (high risk, from smart money API) | -2 |

### Blocklist Triggers (automatic, 24h)

- Confirmed exploit or hack report
- Exchange halt or delisting announcement
- Regulatory enforcement action
- tokenRiskLevel = 3 AND negative news simultaneously
- Volume < $5M (re-check each cycle; remove from blocklist if volume recovers)

---

## Sentiment Snapshot Format

Save to memory/sentiment-YYYY-MM-DD-HH.json after each Layer 1 scan:

```json
{
  "ts": "ISO8601",
  "symbols": {
    "BTCUSDT": {
      "sentiment_score": 6,
      "signals": {
        "trending_rank": 3,
        "social_hype_rank": 8,
        "smart_money": "BUY",
        "topic": "Bitcoin ETF inflows",
        "meme_rank": null,
        "news": "none"
      },
      "proceed_to_technical": true
    },
    "PEPEUSDT": {
      "sentiment_score": 5,
      "signals": {
        "trending_rank": 5,
        "social_hype_rank": 2,
        "smart_money": null,
        "topic": "Meme season rally",
        "meme_rank": 7,
        "news": "none"
      },
      "proceed_to_technical": true
    },
    "XYZUSDT": {
      "sentiment_score": -3,
      "signals": {
        "smart_money": "SELL",
        "news": "exploit reported"
      },
      "proceed_to_technical": false,
      "blocklisted_until": "ISO8601"
    }
  }
}
```

---

## Event-Driven Exit Rule

If a position is open and a negative event is detected during any Layer 1 scan:
- Sentiment Score drops to <= 0 → trigger immediate exit
- Log reason_close as "event-driven exit: [event description]"

---

## Version History

| Date | Change | Source |
|------|--------|--------|
| v1 | Initial event-driven layer with basic sentiment scoring | Design |
| v2 | Added real API endpoints for meme-rush and crypto-market-rank | Full implementation |
| v2 | Dynamic watchlist construction — meme coins now included per cycle | Full implementation |
