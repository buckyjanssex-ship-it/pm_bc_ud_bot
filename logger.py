"""logger.py — Append trade records to CSV."""
import csv
import os
import logging

log = logging.getLogger("logger")

FIELDS = [
    "trade_id", "edge", "direction", "token_price", "prob", "ev",
    "stake", "open_price", "spot_at_entry", "oracle_at_entry",
    "oracle_age", "delta_abs", "time_left", "window_ts",
    "entry_ts", "settle_ts", "result", "pnl",
    "window_result", "oracle_at_close", "spot_at_close",
    "bankroll_after", "details",
]


class TradeLogger:
    def __init__(self, path: str):
        self.path = path
        self._ensure_header()

    def _ensure_header(self):
        if not os.path.exists(self.path):
            with open(self.path, "w", newline="") as f:
                csv.DictWriter(f, fieldnames=FIELDS).writeheader()
            log.info(f"[CSV] Created {self.path}")
        else:
            log.info(f"[CSV] Appending to {self.path}")

    def write(self, trade: dict):
        row = {k: trade.get(k, "") for k in FIELDS}
        with open(self.path, "a", newline="") as f:
            csv.DictWriter(f, fieldnames=FIELDS).writerow(row)
        log.debug(f"[CSV] #{trade['trade_id']} written")
