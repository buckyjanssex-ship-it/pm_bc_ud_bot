"""streams.py — Three real WebSocket data streams with auto-reconnect."""
import asyncio
import json
import logging
import time

import websockets
from websockets.exceptions import ConnectionClosed

log = logging.getLogger("streams")


class BaseStream:
    name = "BASE"

    def __init__(self, state, cfg):
        self.state = state
        self.cfg   = cfg
        self._delay = 2.0

    async def run(self):
        while True:
            try:
                log.info(f"[{self.name}] Connecting…")
                await self._connect()
                self._delay = 2.0
            except (ConnectionClosed, OSError, asyncio.TimeoutError) as e:
                log.warning(f"[{self.name}] Lost connection: {e}  retry in {self._delay:.0f}s")
            except Exception as e:
                log.error(f"[{self.name}] Error: {e}", exc_info=True)
            await asyncio.sleep(self._delay)
            self._delay = min(self._delay * 1.5, 30.0)


# ── Stream 1: Binance spot ─────────────────────────────────────────────────────
class BinanceStream(BaseStream):
    """wss://stream.binance.com — real BTC/USDT trade price, ~100ms update"""
    name = "BINANCE"

    async def _connect(self):
        async with websockets.connect(
            self.cfg.binance_wss, ping_interval=20, ping_timeout=10
        ) as ws:
            log.info(f"[{self.name}] ✓ Connected")
            self.state.binance_ok = True
            async for raw in ws:
                msg = json.loads(raw)
                price = float(msg["p"])
                self.state.spot_price     = price
                self.state.last_binance_ts = time.time()
        self.state.binance_ok = False


# ── Stream 2: Chainlink oracle via Polymarket RTDS ─────────────────────────────
class OracleStream(BaseStream):
    """
    wss://ws-live-data.polymarket.com
    Chainlink BTC/USD — the exact price Polymarket uses for resolution.
    Updates when price moves >0.5% OR heartbeat ~15-30s.
    """
    name = "ORACLE"

    SUBSCRIBE = json.dumps({
        "action": "subscribe",
        "subscriptions": [{
            "topic":   "crypto_prices_chainlink",
            "type":    "*",
            "filters": '{"symbol":"btc/usd"}',
        }]
    })

    async def _connect(self):
        async with websockets.connect(
            self.cfg.rtds_wss, ping_interval=None, close_timeout=5
        ) as ws:
            await ws.send(self.SUBSCRIBE)
            log.info(f"[{self.name}] ✓ Connected + subscribed")
            self.state.oracle_ok = True

            async def heartbeat():
                while True:
                    await asyncio.sleep(5)
                    try:
                        await ws.send("PING")
                    except Exception:
                        break

            hb = asyncio.create_task(heartbeat())
            try:
                async for raw in ws:
                    if raw in ("PONG", "pong"):
                        continue
                    try:
                        msg = json.loads(raw)
                    except Exception:
                        continue

                    price = (
                        msg.get("price")
                        or (msg.get("data") or {}).get("price")
                    )
                    if price:
                        self.state.oracle_price  = float(price)
                        self.state.oracle_ts     = time.time()
                        self.state.last_oracle_ts = time.time()
                        log.debug(f"[{self.name}] BTC/USD = {price}")
            finally:
                hb.cancel()
        self.state.oracle_ok = False


# ── Stream 3: Polymarket CLOB order book ──────────────────────────────────────
class ClobStream(BaseStream):
    """
    wss://ws-subscriptions-clob.polymarket.com/ws/market
    Real-time best bid/ask for UP and DOWN tokens.
    Re-subscribes automatically when token IDs change (new window).
    """
    name = "CLOB"

    async def _connect(self):
        async with websockets.connect(
            self.cfg.clob_wss, ping_interval=None, close_timeout=5
        ) as ws:
            log.info(f"[{self.name}] ✓ Connected")
            self.state.clob_ok = True

            # Wait for token IDs from market fetcher
            for _ in range(30):
                if self.state.up_token_id:
                    break
                await asyncio.sleep(1)

            await self._subscribe(ws)
            last_window = self.state.current_window

            async def heartbeat():
                while True:
                    await asyncio.sleep(10)
                    try:
                        await ws.send("PING")
                    except Exception:
                        break

            hb = asyncio.create_task(heartbeat())
            try:
                async for raw in ws:
                    if raw in ("PONG", "pong"):
                        continue
                    try:
                        msg = json.loads(raw)
                    except Exception:
                        continue

                    # Re-subscribe on new window
                    cur = self.state.window_ts()
                    if cur != last_window and self.state.up_token_id:
                        await self._subscribe(ws)
                        last_window = cur

                    self._handle(msg)
                    self.state.last_clob_ts = time.time()
            finally:
                hb.cancel()
        self.state.clob_ok = False

    async def _subscribe(self, ws):
        up, down = self.state.up_token_id, self.state.down_token_id
        if not up or not down:
            return
        await ws.send(json.dumps({
            "assets_ids": [up, down],
            "type": "market",
            "custom_feature_enabled": True,
        }))
        log.info(f"[{self.name}] Subscribed UP={up[:12]}… DOWN={down[:12]}…")

    def _handle(self, msg):
        etype = msg.get("event_type", "")
        tid   = msg.get("asset_id", "")

        if etype in ("best_bid_ask", "price_change", "book"):
            asks = msg.get("asks", [])
            if asks:
                best = float(sorted(asks, key=lambda x: float(x["price"]))[0]["price"])
                if tid == self.state.up_token_id:
                    self.state.up_ask = best
                elif tid == self.state.down_token_id:
                    self.state.down_ask = best
