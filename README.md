# Polymarket BTC 5m — DRY RUN Bot

3 real WebSocket streams. Zero real orders. All signals + hypothetical PnL logged to CSV.

## File structure

```
polymarket_bot/
├── bot.py              ← main entry point (run this)
├── config.py           ← all tuneable parameters
├── state.py            ← shared state across streams
├── streams.py          ← 3 WebSocket streams (Binance / Oracle / CLOB)
├── market.py           ← Gamma API market fetcher
├── edge.py             ← OLA / DS / BA edge detection
├── sizing.py           ← Kelly position sizing
├── logger.py           ← CSV trade logger
├── dashboard_server.py ← WebSocket server → browser
├── dashboard.html      ← open in browser (no server needed)
├── requirements.txt
└── .env.example        ← copy to .env and edit
```

## Quick start (local)

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure
cp .env.example .env
# Edit .env if needed (defaults are fine for DRY RUN)

# 3. Run bot
python bot.py

# 4. Open dashboard
# Just open dashboard.html in your browser (double-click or File → Open)
# It connects to ws://localhost:8765 automatically
```

## Quick start (cloud — e.g. AWS EC2 / DigitalOcean)

```bash
# On your server:
git clone <your-repo> && cd polymarket_bot
pip install -r requirements.txt
cp .env.example .env

# Edit .env: set DASHBOARD_HOST=0.0.0.0
nano .env

# Run with nohup so it keeps going after you disconnect
nohup python bot.py > bot.log 2>&1 &

# View logs
tail -f bot.log

# In dashboard.html on your local machine, change WS_URL:
# const WS_URL = "ws://YOUR_SERVER_IP:8765";
# Open firewall port 8765 in your cloud provider's security group
```

## Environment variables (.env)

|Variable      |Default   |Description                              |
|--------------|----------|-----------------------------------------|
|DRY_RUN       |true      |Never set false without testing          |
|BANKROLL      |100.0     |Starting simulated bankroll              |
|KELLY_FRACTION|0.25      |Fractional Kelly (conservative)          |
|LOG_PATH      |trades.csv|CSV output path                          |
|OLA_DELTA     |80        |Spot–oracle gap to trigger OLA ($)       |
|OLA_AGE       |12        |Oracle stale threshold (seconds)         |
|DS_DELTA      |150       |Oracle–open gap to trigger DS ($)        |
|SNIPE_START   |15        |Snipe window open (seconds before close) |
|SNIPE_END     |5         |Snipe window close (seconds before close)|
|DASHBOARD_HOST|0.0.0.0   |WebSocket server bind address            |
|DASHBOARD_PORT|8765      |WebSocket server port                    |

## CSV columns (trades.csv)

|Column         |Description                         |
|---------------|------------------------------------|
|trade_id       |Sequential trade number             |
|edge           |OLA / DS / BA                       |
|direction      |UP / DOWN / BOTH                    |
|token_price    |Price paid (ask) at entry           |
|prob           |Estimated win probability           |
|ev             |Expected value (prob - price - fees)|
|stake          |Kelly-sized stake (simulated USDC)  |
|open_price     |BTC oracle price at window open     |
|spot_at_entry  |Binance spot at trade entry         |
|oracle_at_entry|Chainlink oracle at trade entry     |
|oracle_age     |Oracle age in seconds at entry      |
|delta_abs      |Price gap that triggered the edge   |
|time_left      |Seconds before window close at entry|
|window_ts      |Unix timestamp of window start      |
|entry_ts       |Unix timestamp of trade entry       |
|settle_ts      |Unix timestamp of settlement        |
|result         |WIN / LOSS                          |
|pnl            |Hypothetical profit/loss in USDC    |
|window_result  |UP / DOWN (actual window outcome)   |
|oracle_at_close|Chainlink oracle at window close    |
|spot_at_close  |Binance spot at window close        |
|bankroll_after |Running bankroll after this trade   |
|details        |Human-readable edge details         |

## Monthly review checklist

After 1–2 weeks of data, open trades.csv and analyze:

```python
import pandas as pd
df = pd.read_csv("trades.csv")

# Per-edge win rate
print(df.groupby("edge")["result"].value_counts(normalize=True))

# Win rate by delta bucket
df["delta_bucket"] = pd.cut(df["delta_abs"], bins=[0,50,100,150,200,300,9999])
print(df.groupby(["edge","delta_bucket"])["result"].apply(lambda x: (x=="WIN").mean()))

# Win rate by time_left bucket
df["tl_bucket"] = pd.cut(df["time_left"], bins=[4,7,10,13,16])
print(df.groupby("tl_bucket")["result"].apply(lambda x: (x=="WIN").mean()))

# Overall ROI
print("Total PnL:", df["pnl"].sum())
print("ROI:",       df["pnl"].sum() / df["stake"].sum())
```

Adjust thresholds in .env based on what you find:

- If OLA win rate < 55%: raise OLA_DELTA (e.g. 80 → 120)
- If DS win rate < 55%: raise DS_DELTA (e.g. 150 → 200)
- If BA never fires: it’s working correctly (very rare arb)

## 3 WebSocket streams

|Stream |URL                                                 |Data                                               |
|-------|----------------------------------------------------|---------------------------------------------------|
|Binance|wss://stream.binance.com:9443/ws/btcusdt@trade      |Real BTC spot ~100ms                               |
|RTDS   |wss://ws-live-data.polymarket.com                   |Chainlink BTC/USD oracle (same as resolution price)|
|CLOB   |wss://ws-subscriptions-clob.polymarket.com/ws/market|Real UP/DOWN token best ask                        |