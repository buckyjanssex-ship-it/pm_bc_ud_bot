"""market.py — Fetch current Polymarket market from Gamma API."""
import json
import logging
import time

import aiohttp

log = logging.getLogger("market")


class MarketFetcher:
    def __init__(self, cfg):
        self.cfg = cfg

    async def refresh(self, state):
        ts   = state.window_ts()
        slug = f"btc-updown-5m-{ts}"
        url  = f"{self.cfg.gamma_api}/events?slug={slug}&limit=1"

        try:
            async with aiohttp.ClientSession() as s:
                async with s.get(url, timeout=aiohttp.ClientTimeout(total=8)) as r:
                    if r.status != 200:
                        log.warning(f"[MARKET] Gamma API {r.status} for {slug}")
                        return
                    events = await r.json()
        except Exception as e:
            log.error(f"[MARKET] Fetch error: {e}")
            return

        if not events:
            log.warning(f"[MARKET] No event found for slug: {slug}")
            return

        event   = events[0]
        markets = event.get("markets", [])

        up_m = dn_m = None
        for m in markets:
            q = (m.get("question") or m.get("groupItemTitle") or "").lower()
            if any(k in q for k in ("higher", "up", "above")):
                up_m = m
            elif any(k in q for k in ("lower", "down", "below")):
                dn_m = m
        # fallback
        if not up_m and len(markets) >= 1: up_m = markets[0]
        if not dn_m and len(markets) >= 2: dn_m = markets[1]

        def best_ask(m):
            try:
                prices = json.loads(m.get("outcomePrices") or "[0.5]")
                return float(prices[0])
            except Exception:
                return 0.50

        if up_m:
            tids = up_m.get("clobTokenIds") or []
            state.up_token_id = tids[0] if tids else None
            state.up_ask      = best_ask(up_m)
        if dn_m:
            tids = dn_m.get("clobTokenIds") or []
            state.down_token_id = tids[0] if tids else None
            state.down_ask      = best_ask(dn_m)

        open_p = event.get("openPrice") or event.get("startPrice")
        if open_p:
            state.open_price = float(open_p)
        elif state.oracle_price:
            state.open_price = state.oracle_price
        elif state.spot_price:
            state.open_price = state.spot_price

        state.current_window = ts
        state.market_slug    = slug

        log.info(f"[MARKET] {slug} | open=${state.open_price} "
                 f"UP={state.up_ask:.2f} DOWN={state.down_ask:.2f} "
                 f"upToken={str(state.up_token_id)[:12]}…")
