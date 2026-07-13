"""CLI smoke client for the /ws/sim WebSocket backend (TT-75).

Connects to a running FastAPI server, requests a short paired sim, prints
the frame count plus the last frame's ``improvements`` block, and exits 0
on success / 1 on any protocol violation.

Usage::

    .venv/Scripts/python.exe scripts/ws_smoke.py [--url WS_URL] [--duration 10]

Run after launching the API:

    .venv/Scripts/python.exe -m uvicorn src.serving.app:app \\
        --host 127.0.0.1 --port 8000 --log-level info
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from typing import Any

import websockets
from loguru import logger

_REQUIRED_FRAME_KEYS: frozenset[str] = frozenset(
    {
        "type",
        "step",
        "sim_time_s",
        "baseline",
        "smart",
        "decisions",
        "extensions",
        "api_available",
        "policy",
        "improvements",
    }
)


async def _run(url: str, duration_s: int, policy: str, rush_hour: bool) -> int:
    """Drive one start→done cycle. Returns process exit code."""
    logger.info("connecting to {}", url)
    async with websockets.connect(url, max_size=None) as ws:
        ready = json.loads(await ws.recv())
        if ready.get("type") != "ready":
            logger.error("expected ready, got {}", ready)
            return 1

        await ws.send(
            json.dumps(
                {
                    "action": "start",
                    "duration_s": duration_s,
                    "policy": policy,
                    "rush_hour": rush_hour,
                }
            )
        )

        frame_count = 0
        last_frame: dict[str, Any] | None = None
        first_frame_keys: set[str] | None = None

        while True:
            raw = await ws.recv()
            msg = json.loads(raw)
            msg_type = msg.get("type")
            if msg_type == "frame":
                frame_count += 1
                last_frame = msg
                if first_frame_keys is None:
                    first_frame_keys = set(msg.keys())
            elif msg_type == "done":
                logger.info("server reported total_steps={}", msg.get("total_steps"))
                break
            elif msg_type == "error":
                logger.error("server error: {}", msg.get("message"))
                return 1
            else:
                logger.warning("unexpected message: {}", msg)

    print(f"frame_count={frame_count}")
    if first_frame_keys is not None:
        missing = _REQUIRED_FRAME_KEYS - first_frame_keys
        extra = first_frame_keys - _REQUIRED_FRAME_KEYS
        print(f"first_frame_keys={sorted(first_frame_keys)}")
        if missing:
            print(f"MISSING_KEYS={sorted(missing)}", file=sys.stderr)
            return 1
        if extra:
            print(f"extra_keys={sorted(extra)}")
    if last_frame is not None:
        print(f"last_improvements={last_frame['improvements']}")
        print(f"last_policy={last_frame['policy']}")
        print(f"last_api_available={last_frame['api_available']}")

    if frame_count <= 5:
        print(f"FAIL: only {frame_count} frames (expected > 5)", file=sys.stderr)
        return 1
    return 0


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="WS smoke client for /ws/sim")
    parser.add_argument("--url", default="ws://127.0.0.1:8000/ws/sim")
    parser.add_argument("--duration", type=int, default=10, help="duration_s")
    parser.add_argument("--policy", default="max-pressure")
    parser.add_argument(
        "--no-rush-hour",
        dest="rush_hour",
        action="store_false",
        help="Disable rush-hour demand profile (default: enabled)",
    )
    parser.set_defaults(rush_hour=True)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    return asyncio.run(
        _run(
            url=args.url,
            duration_s=args.duration,
            policy=args.policy,
            rush_hour=args.rush_hour,
        )
    )


if __name__ == "__main__":
    sys.exit(main())
