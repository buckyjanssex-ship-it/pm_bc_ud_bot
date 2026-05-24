"""dashboard_server.py — WebSocket server that pushes live state to the HTML dashboard."""
import asyncio
import json
import logging
import time

import websockets

log = logging.getLogger("dashboard")


class DashboardServer:
    def __init__(self, state, cfg):
        self.state   = state
        self.cfg     = cfg
        self.clients = set()

    async def run(self):
        host = self.cfg.dashboard_host
        port = self.cfg.dashboard_port
        log.info(f"[DASH] WebSocket server on ws://{host}:{port}")
        async with websockets.serve(self._handler, host, port):
            await self._broadcast_loop()

    async def _handler(self, ws, path="/"):
        self.clients.add(ws)
        ip = ws.remote_address[0] if ws.remote_address else "?"
        log.info(f"[DASH] Client connected: {ip}")
        try:
            # Send full state immediately on connect
            await ws.send(json.dumps(self.state.to_dashboard_dict()))
            await ws.wait_closed()
        except Exception:
            pass
        finally:
            self.clients.discard(ws)
            log.info(f"[DASH] Client disconnected: {ip}")

    async def _broadcast_loop(self):
        while True:
            await asyncio.sleep(1.0)   # push every second
            if not self.clients:
                continue
            data = json.dumps(self.state.to_dashboard_dict())
            dead = set()
            for ws in self.clients.copy():
                try:
                    await ws.send(data)
                except Exception:
                    dead.add(ws)
            self.clients -= dead
