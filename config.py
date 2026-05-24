"""config.py — All tuneable parameters loaded from .env"""
import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

@dataclass
class BotConfig:
    # ── Mode ─────────────────────────────────────────────────────────────
    dry_run: bool  = True       # Never set False without thorough testing

    # ── Bankroll / sizing ─────────────────────────────────────────────────
    initial_bankroll:  float = 100.0
    kelly_fraction:    float = 0.25   # fractional Kelly
    max_position_pct:  float = 0.15   # max 15% per trade
    min_stake:         float = 0.50

    # ── Fees ─────────────────────────────────────────────────────────────
    gas_usd:          float = 0.01
    polymarket_fee:   float = 0.02    # taker fee

    # ── OLA thresholds ────────────────────────────────────────────────────
    ola_min_delta:     float = 80.0   # spot vs oracle gap ($)
    ola_min_age:       float = 12.0   # oracle stale seconds
    ola_min_ev:        float = 0.015
    ola_max_price:     float = 0.96

    # ── DS thresholds ─────────────────────────────────────────────────────
    ds_min_delta:      float = 150.0  # oracle vs open gap ($)
    ds_min_ev:         float = 0.015
    ds_max_price:      float = 0.96

    # ── BA thresholds ─────────────────────────────────────────────────────
    ba_max_total:      float = 0.97   # UP ask + DOWN ask
    ba_min_profit:     float = 0.005

    # ── Timing ────────────────────────────────────────────────────────────
    snipe_start: int = 15
    snipe_end:   int = 5

    # ── API endpoints ─────────────────────────────────────────────────────
    gamma_api:   str = "https://gamma-api.polymarket.com"
    clob_rest:   str = "https://clob.polymarket.com"
    binance_wss: str = "wss://stream.binance.com:9443/ws/btcusdt@trade"
    rtds_wss:    str = "wss://ws-live-data.polymarket.com"
    clob_wss:    str = "wss://ws-subscriptions-clob.polymarket.com/ws/market"

    # ── Output ────────────────────────────────────────────────────────────
    log_path:        str = "trades.csv"
    dashboard_host:  str = "0.0.0.0"
    dashboard_port:  int = 8765

    @classmethod
    def from_env(cls) -> "BotConfig":
        c = cls()
        c.dry_run           = os.getenv("DRY_RUN", "true").lower() != "false"
        c.initial_bankroll  = float(os.getenv("BANKROLL",        c.initial_bankroll))
        c.kelly_fraction    = float(os.getenv("KELLY_FRACTION",  c.kelly_fraction))
        c.log_path          = os.getenv("LOG_PATH",              c.log_path)
        c.ola_min_delta     = float(os.getenv("OLA_DELTA",       c.ola_min_delta))
        c.ola_min_age       = float(os.getenv("OLA_AGE",         c.ola_min_age))
        c.ds_min_delta      = float(os.getenv("DS_DELTA",        c.ds_min_delta))
        c.snipe_start       = int(os.getenv("SNIPE_START",       c.snipe_start))
        c.snipe_end         = int(os.getenv("SNIPE_END",         c.snipe_end))
        c.dashboard_host    = os.getenv("DASHBOARD_HOST",        c.dashboard_host)
        c.dashboard_port    = int(os.getenv("DASHBOARD_PORT",    c.dashboard_port))
        return c
