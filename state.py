"""state.py — Shared state across all async tasks."""
import time
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any


@dataclass
class BotState:
    bankroll: float = 100.0

    # Price feeds
    spot_price:   Optional[float] = None
    oracle_price: Optional[float] = None
    oracle_ts:    float = 0.0

    # Market
    open_price:    Optional[float] = None
    up_ask:        float = 0.50
    down_ask:      float = 0.50
    up_token_id:   Optional[str] = None
    down_token_id: Optional[str] = None
    current_window: int = 0
    market_slug:   str = ""

    # Session stats
    total_trades: int   = 0
    wins:         int   = 0
    total_pnl:    float = 0.0
    peak_bankroll: float = 100.0
    max_drawdown:  float = 0.0
    _trade_id:    int   = 0

    # Per-window
    fired:          set  = field(default_factory=set)
    pending_trades: list = field(default_factory=list)

    # Recent history for dashboard (last 200 entries)
    settled_trades: list = field(default_factory=list)
    equity_curve:   list = field(default_factory=list)  # [(ts, bankroll)]

    # Stream health
    binance_ok:  bool = False
    oracle_ok:   bool = False
    clob_ok:     bool = False
    last_binance_ts: float = 0.0
    last_oracle_ts:  float = 0.0
    last_clob_ts:    float = 0.0

    def window_ts(self) -> int:
        now = int(time.time())
        return now - (now % 300)

    def time_left(self) -> float:
        return max(0.0, self.current_window + 300 - time.time())

    def oracle_age(self) -> float:
        return 999.0 if self.oracle_ts == 0 else time.time() - self.oracle_ts

    def new_window(self, wts: int):
        self.current_window = wts
        self.fired = set()

    def next_trade_id(self) -> int:
        self._trade_id += 1
        return self._trade_id

    def record_pnl(self, pnl: float):
        self.bankroll += pnl
        self.total_pnl += pnl
        if self.bankroll > self.peak_bankroll:
            self.peak_bankroll = self.bankroll
        dd = (self.peak_bankroll - self.bankroll) / self.peak_bankroll
        if dd > self.max_drawdown:
            self.max_drawdown = dd
        self.equity_curve.append((time.time(), round(self.bankroll, 4)))
        if len(self.equity_curve) > 500:
            self.equity_curve = self.equity_curve[-500:]

    def to_dashboard_dict(self) -> Dict[str, Any]:
        tl = self.time_left()
        wt = self.total_trades
        wr = self.wins / wt if wt > 0 else 0
        roi = self.total_pnl / 100.0   # vs initial bankroll

        return {
            "ts":            time.time(),
            "bankroll":      round(self.bankroll, 2),
            "total_pnl":     round(self.total_pnl, 2),
            "roi_pct":       round(roi * 100, 2),
            "total_trades":  wt,
            "wins":          self.wins,
            "win_rate":      round(wr, 4),
            "max_drawdown":  round(self.max_drawdown * 100, 2),
            "peak_bankroll": round(self.peak_bankroll, 2),

            # Prices
            "spot_price":   self.spot_price,
            "oracle_price": self.oracle_price,
            "open_price":   self.open_price,
            "oracle_age":   round(self.oracle_age(), 1),
            "up_ask":       round(self.up_ask, 4),
            "down_ask":     round(self.down_ask, 4),

            # Window
            "time_left":      round(tl, 1),
            "current_window": self.current_window,
            "market_slug":    self.market_slug,
            "in_snipe":       5 <= tl <= 15,

            # Stream health
            "binance_ok":   self.binance_ok,
            "oracle_ok":    self.oracle_ok,
            "clob_ok":      self.clob_ok,
            "binance_lag":  round(time.time() - self.last_binance_ts, 1) if self.last_binance_ts else None,
            "oracle_lag":   round(time.time() - self.last_oracle_ts,  1) if self.last_oracle_ts else None,
            "clob_lag":     round(time.time() - self.last_clob_ts,    1) if self.last_clob_ts else None,

            # Pending
            "pending_count": len(self.pending_trades),
            "pending_trades": [
                {k: v for k, v in t.items()
                 if k in ("trade_id","edge","direction","token_price","prob","ev","stake","details","entry_ts")}
                for t in self.pending_trades
            ],

            # Recent settled (last 30)
            "recent_trades": self.settled_trades[-30:],

            # Equity curve (last 200 points)
            "equity_curve": self.equity_curve[-200:],

            # Per-edge breakdown
            "by_edge": self._edge_breakdown(),
        }

    def _edge_breakdown(self):
        result = {}
        for edge in ("OLA", "DS", "BA"):
            ts = [t for t in self.settled_trades if t["edge"] == edge]
            ws = [t for t in ts if t["result"] == "WIN"]
            pnl = sum(t["pnl"] for t in ts)
            staked = sum(t["stake"] for t in ts)
            result[edge] = {
                "trades": len(ts),
                "wins":   len(ws),
                "win_rate": round(len(ws)/len(ts), 4) if ts else 0,
                "pnl":    round(pnl, 4),
                "roi":    round(pnl/staked*100, 2) if staked else 0,
            }
        return result
