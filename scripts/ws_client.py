#!/usr/bin/env python3
"""Console WebSocket client: subscribe to one resource and print every event on the same connection.

    python3 scripts/ws_client.py --resource 4046-R1 --token "$ADMIN_TOKEN"
"""
import argparse
import asyncio
import json
import sys

import websockets


async def run(url: str, token: str, resource: str, count: int):
    async with websockets.connect(f"{url}?token={token}") as ws:
        await ws.send(json.dumps({"action": "subscribe", "resourceId": resource}))
        print("<-", await ws.recv(), flush=True)
        received = 0
        while count == 0 or received < count:
            print("<-", await ws.recv(), flush=True)
            received += 1


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--url", default="ws://localhost:8080/ws")
    p.add_argument("--token", required=True)
    p.add_argument("--resource", default="4046-R1")
    p.add_argument("--events", type=int, default=0, help="stop after N events (0 = run until Ctrl+C)")
    args = p.parse_args()
    try:
        asyncio.run(run(args.url, args.token, args.resource, args.events))
    except KeyboardInterrupt:
        pass
    except websockets.exceptions.InvalidStatus as exc:
        print(f"handshake rejected: HTTP {exc.response.status_code}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
