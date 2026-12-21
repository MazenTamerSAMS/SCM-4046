"""Tracks WebSocket subscribers per resource and pushes events to them."""
import logging
from collections import defaultdict

from fastapi import WebSocket

log = logging.getLogger("loan.hub")


class Hub:
    def __init__(self):
        self._subs: dict[str, set[WebSocket]] = defaultdict(set)

    def subscribe(self, resource_id: str, ws: WebSocket):
        self._subs[resource_id].add(ws)

    def unsubscribe(self, resource_id: str, ws: WebSocket):
        self._subs[resource_id].discard(ws)

    def remove(self, ws: WebSocket):
        for members in self._subs.values():
            members.discard(ws)

    async def publish(self, resource_id: str, event: dict):
        for ws in list(self._subs.get(resource_id, ())):
            try:
                await ws.send_json(event)
            except Exception:  # a dead socket must never fail the REST call that triggered it
                log.info("dropping dead subscriber for %s", resource_id)
                self.remove(ws)
