#!/bin/bash
# Launch paper trading v3 session
# Starts sentiment refresher v4 in background, then runs engine v3

BASE="/root/.openclaw/workspace/paper-trading"
cd "$BASE"

echo "🚀 Starting Paper Trading v3 Session"
echo "   Sentiment v4 (Dynamic) + Engine v3 (Futures simulation)"
echo ""

# Kill any previous sessions
pkill -f sentiment_refresher_v3.py 2>/dev/null
pkill -f engine_v3.py 2>/dev/null

# Clean up old sentiment cache to force fresh scan
rm -f sentiment-cache.json

# Start sentiment refresher in background
echo "▶ Starting Sentiment Refresher v4..."
python3 sentiment_refresher_v3.py >> /tmp/sentiment-v3.log 2>&1 &
SENT_PID=$!
echo "  PID: $SENT_PID"

# Wait for first sentiment scan to complete (up to 60s)
echo "  Waiting for first sentiment scan..."
for i in $(seq 1 60); do
    if [ -f sentiment-cache.json ]; then
        echo "  ✅ Sentiment cache ready (${i}s)"
        break
    fi
    sleep 1
done

if [ ! -f sentiment-cache.json ]; then
    echo "  ⚠ Sentiment cache not ready — using fallback scores"
fi

# Start engine
echo ""
echo "▶ Starting Engine v3..."
python3 engine_v3.py
ENGINE_EXIT=$?

# Cleanup
kill $SENT_PID 2>/dev/null
echo ""
echo "✅ Session complete. Engine exit code: $ENGINE_EXIT"
echo "   Final report: $BASE/final-report.md"
echo "   Trade log:    $BASE/trade-log.md"
