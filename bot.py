"""
bot.py — Polymarket BTC 5m DRY RUN Bot
=======================================
Runs 3 real WebSocket streams. No real orders placed.
All signals + hypothetical PnL logged to CSV.

Usage:
  cp .env.example .env      # edit settings
  pip install -r requirements.txt
  python bot.py

Dashboard:
  Open dashboard.html in your browser after bot starts.
  It connects to ws://localhost:8765 automatically.
"""
import asyncio
import logging
import time

from config import BotConfig
from state import BotState
from streams import BinanceStream, OracleStream, ClobStream
from market import MarketFetcher
from edge import EdgeDetector
from sizing import kelly_size
from logger import TradeLogger
from dashboard_server import DashboardServer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("bot")


async def main():
    cfg   = BotConfig.from_env()
    state = BotState(bankroll=cfg.initial_bankroll,
                     peak_bankroll=cfg.initial_bankroll)
    state.equity_curve.append((time.time(), cfg.initial_bankroll))

    fetcher  = MarketFetcher(cfg)
    detector = EdgeDetector(cfg)
    tlog     = TradeLogger(cfg.log_path)
    dash     = DashboardServer(state, cfg)

    log.info("=" * 60)
    log.info("  Polymarket BTC 5m DRY RUN Bot")
    log.info(f"  Bankroll : ${cfg.initial_bankroll:.2f}")
    log.info(f"  Kelly    : {cfg.kelly_fraction}  MaxPos: {cfg.max_position_pct*100:.0f}%")
    log.info(f"  CSV log  : {cfg.log_path}")
    log.info(f"  Dashboard: ws://{cfg.dashboard_host}:{cfg.dashboard_port}")
    log.info(f"  DRY_RUN  : {cfg.dry_run}   (no real orders)")
    log.info("=" * 60)

    await fetcher.refresh(state)

    await asyncio.gather(
        BinanceStream(state, cfg).run(),
        OracleStream(state, cfg).run(),
        ClobStream(state, cfg).run(),
        dash.run(),
        _decision_loop(state, cfg, fetcher, detector, tlog),
    )


async def _decision_loop(state, cfg, fetcher, detector, tlog):
    last_window = None
    last_status = 0

    while True:
        try:
            cur = state.window_ts()

            # ── New window ────────────────────────────────────────────────
            if cur != last_window:
                log.info(f"\n{'─'*60}")
                log.info(f"[WINDOW] ts={cur}  tl={state.time_left():.0f}s")

                if last_window is not None:
                    _settle(state, tlog)

                state.new_window(cur)
                await fetcher.refresh(state)
                last_window = cur

            # ── Edge detection ────────────────────────────────────────────
            if state.spot_price and state.open_price:
                for sig in detector.detect(state):
                    key = f"{cur}-{sig['edge']}"
                    if key in state.fired:
                        continue
                    state.fired.add(key)
                    _enter(state, cfg, sig, tlog)

            # ── Periodic status log ───────────────────────────────────────
            now = time.time()
            if now - last_status >= 30:
                last_status = now
                tl = state.time_left()
                log.info(
                    f"[STATUS] tl={tl:.0f}s | "
                    f"spot=${state.spot_price or 0:.0f} | "
                    f"oracle=${state.oracle_price or 0:.0f} | "
                    f"open=${state.open_price or 0:.0f} | "
                    f"UP={state.up_ask:.3f} DN={state.down_ask:.3f} | "
                    f"bankroll=${state.bankroll:.2f} | "
                    f"pnl={state.total_pnl:+.2f} | "
                    f"trades={state.total_trades} | "
                    f"wr={state.wins/state.total_trades:.0%}" if state.total_trades else
                    f"[STATUS] tl={tl:.0f}s spot=${state.spot_price or 0:.0f} (no trades yet)"
                )

        except Exception as e:
            log.error(f"[LOOP] {e}", exc_info=True)

        await asyncio.sleep(0.5)


def _enter(state, cfg, sig, tlog):
    stake = kelly_size(
        bankroll=state.bankroll,
        prob=sig["prob"],
        token_price=sig["token_price"],
        kelly_fraction=cfg.kelly_fraction,
        max_pct=cfg.max_position_pct,
        min_stake=cfg.min_stake,
    )
    if stake <= 0:
        log.info(f"[SKIP] {sig['edge']} EV={sig['ev']:.3f} — stake too small")
        return

    trade = {
        "trade_id":         state.next_trade_id(),
        "edge":             sig["edge"],
        "direction":        sig["direction"],
        "token_price":      sig["token_price"],
        "prob":             sig["prob"],
        "ev":               sig["ev"],
        "stake":            stake,
        "open_price":       state.open_price,
        "spot_at_entry":    state.spot_price,
        "oracle_at_entry":  state.oracle_price,
        "oracle_age":       sig["oracle_age"],
        "delta_abs":        sig["delta_abs"],
        "time_left":        sig["time_left"],
        "window_ts":        state.current_window,
        "entry_ts":         time.time(),
        "details":          sig["details"],
        "settled":          False,
        "result":           None,
        "pnl":              None,
    }

    state.bankroll    -= stake
    state.pending_trades.append(trade)

    log.info(
        f"[{'SIM' if cfg.dry_run else 'TRADE'}] "
        f"#{trade['trade_id']} {sig['edge']} {sig['direction']} "
        f"@ {sig['token_price']:.3f} | stake=${stake:.2f} | "
        f"prob={sig['prob']:.0%} | EV={sig['ev']:.3f} | {sig['details']}"
    )


def _settle(state, tlog):
    if not state.pending_trades:
        return

    ora   = state.oracle_price
    open_ = state.open_price

    if ora and open_:
        result = "UP" if ora >= open_ else "DOWN"
    else:
        result = "UNKNOWN"

    log.info(f"[SETTLE] result={result}  oracle={ora}  open={open_}")

    for t in state.pending_trades:
        win = True if t["direction"] == "BOTH" else (t["direction"] == result)
        pnl = (t["stake"] / t["token_price"] - t["stake"]) if win else -t["stake"]
        pnl = round(pnl, 4)

        t.update({
            "settled":          True,
            "result":           "WIN" if win else "LOSS",
            "pnl":              pnl,
            "settle_ts":        time.time(),
            "window_result":    result,
            "oracle_at_close":  ora,
            "spot_at_close":    state.spot_price,
        })

        # Return stake + pnl, update stats
        state.bankroll   += t["stake"]
        state.total_trades += 1
        if win:
            state.wins += 1
        state.record_pnl(pnl)

        t["bankroll_after"] = round(state.bankroll, 4)
        state.settled_trades.append(t)
        if len(state.settled_trades) > 500:
            state.settled_trades = state.settled_trades[-500:]

        tlog.write(t)

        emoji = "✅" if win else "❌"
        log.info(
            f"  {emoji} #{t['trade_id']} {t['edge']} {t['direction']} "
            f"→ {t['result']}  pnl={pnl:+.2f}  bankroll=${state.bankroll:.2f}"
        )

    state.pending_trades.clear()

    # Print session summary
    if state.total_trades > 0:
        log.info(
            f"[SESSION] trades={state.total_trades} "
            f"wr={state.wins/state.total_trades:.0%} "
            f"pnl={state.total_pnl:+.2f} "
            f"bankroll=${state.bankroll:.2f} "
            f"maxDD={state.max_drawdown:.1%}"
        )


if __name__ == "__main__":
    asyncio.run(main())
