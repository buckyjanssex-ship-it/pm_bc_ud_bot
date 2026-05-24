"""edge.py — Detect OLA / DS / BA edges from current state."""
import time
from typing import List, Dict, Any


class EdgeDetector:
    def __init__(self, cfg):
        self.cfg = cfg

    def detect(self, state) -> List[Dict[str, Any]]:
        signals = []
        tl      = state.time_left()
        cfg     = self.cfg

        if not state.spot_price or not state.open_price:
            return signals

        oracle    = state.oracle_price or state.spot_price
        ora_age   = state.oracle_age()
        in_snipe  = cfg.snipe_end <= tl <= cfg.snipe_start

        spot_vs_oracle = state.spot_price - oracle
        delta          = oracle - state.open_price
        delta_abs      = abs(delta)
        fee            = cfg.gas_usd + cfg.polymarket_fee

        # ── OLA: Oracle Lag Arb ──────────────────────────────────────────
        # Fire only inside snipe window (last 15-5s)
        if (in_snipe
                and abs(spot_vs_oracle) >= cfg.ola_min_delta
                and ora_age >= cfg.ola_min_age):

            direction = "UP" if spot_vs_oracle > 0 else "DOWN"
            tp        = state.up_ask if direction == "UP" else state.down_ask
            prob      = 0.72   # based on historical Chainlink lag studies
            ev        = prob - tp - fee

            if ev >= cfg.ola_min_ev and tp <= cfg.ola_max_price:
                signals.append({
                    "edge":        "OLA",
                    "direction":   direction,
                    "token_price": tp,
                    "prob":        prob,
                    "ev":          round(ev, 4),
                    "oracle_age":  round(ora_age, 1),
                    "delta_abs":   round(abs(spot_vs_oracle), 1),
                    "time_left":   round(tl, 1),
                    "details":     f"spot-oracle Δ${abs(spot_vs_oracle):.0f} | age {ora_age:.0f}s",
                })

        # ── DS: Delta Snipe ──────────────────────────────────────────────
        if in_snipe and delta_abs >= cfg.ds_min_delta:
            direction = "UP" if delta > 0 else "DOWN"
            tp        = state.up_ask if direction == "UP" else state.down_ask
            # Prob rises with delta and proximity to close
            prob      = min(0.95, 0.65 + delta_abs / 3000 + (cfg.snipe_start - tl) / 120)
            ev        = prob - tp - fee

            if ev >= cfg.ds_min_ev and tp <= cfg.ds_max_price:
                signals.append({
                    "edge":        "DS",
                    "direction":   direction,
                    "token_price": tp,
                    "prob":        round(prob, 4),
                    "ev":          round(ev, 4),
                    "oracle_age":  round(ora_age, 1),
                    "delta_abs":   round(delta_abs, 1),
                    "time_left":   round(tl, 1),
                    "details":     f"oracle-open Δ${delta:.0f} | {tl:.0f}s left",
                })

        # ── BA: Book Arb ─────────────────────────────────────────────────
        total = state.up_ask + state.down_ask
        if total < cfg.ba_max_total:
            profit = 1.0 - total - cfg.gas_usd * 2
            if profit >= cfg.ba_min_profit:
                signals.append({
                    "edge":        "BA",
                    "direction":   "BOTH",
                    "token_price": round(total / 2, 4),
                    "prob":        1.0,
                    "ev":          round(profit, 4),
                    "oracle_age":  round(ora_age, 1),
                    "delta_abs":   0.0,
                    "time_left":   round(tl, 1),
                    "details":     f"UP {state.up_ask:.2f} + DOWN {state.down_ask:.2f} = {total:.2f}",
                })

        return signals
