"""WebSocket bridge that translates ``iter_paired`` into JSON sim frames (TT-75).

The ``simulation.control.live.iter_paired`` generator is synchronous and
blocks on TraCI step calls.  This module wraps it in an async-friendly
producer so a FastAPI WebSocket handler can stream JSON frames to a Next.js
front-end without starving the event loop.

Wire contract (server → client per step)::

    {
      "type": "frame",
      "step": int,
      "sim_time_s": float,
      "baseline": {
        "vehicles": [{"id", "x", "y", "heading", "speed"}, ...],
        "queue": int,
        "signal_state": str,
        "phase": int,
        "phase_elapsed_s": float
      },
      "smart": { ...same shape... },
      "decisions": int,
      "extensions": int,
      "api_available": bool,
      "policy": str,
      "improvements": {
        "queue_reduction_pct": float,
        "delay_reduction_pct": float
      }
    }

Lifecycle messages: ``{"type": "ready"}``, ``{"type": "done", ...}``,
``{"type": "error", "message": ...}``.

The generator's native payload uses ``left`` / ``right`` (baseline / smart)
keys, ``angle`` for vehicle heading, and a single ``queue_total`` field.
We translate to the front-end contract here so the upstream generator
stays untouched.
"""
from __future__ import annotations

import asyncio
import time
from collections.abc import Iterator
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from loguru import logger
from starlette.websockets import WebSocketState

# Threshold for delay-as-queue proxy — keeps the second improvement metric live
# while the generator does not yet emit a separate per-step delay total.
_DELAY_PROXY_WEIGHT_S: float = 1.0


def _translate_side(side: dict[str, Any], *, phase_elapsed_s: float) -> dict[str, Any]:
    """Map an ``iter_paired`` side payload to the wire contract."""
    vehicles = [
        {
            "id": v["id"],
            "x": float(v["x"]),
            "y": float(v["y"]),
            "heading": float(v.get("angle", 0.0)),
            "speed": float(v["speed"]),
            "kind": str(v.get("kind", "car")),
        }
        for v in side.get("vehicles", [])
    ]
    return {
        "vehicles": vehicles,
        "queue": int(side.get("queue_total", 0)),
        "signal_state": str(side.get("signal_state", "")),
        "phase": int(side.get("phase", 0)),
        "phase_elapsed_s": float(phase_elapsed_s),
    }


def _frame_from_state(
    state: dict[str, Any],
    *,
    baseline_phase_elapsed: float,
    smart_phase_elapsed: float,
    extensions: int,
    improvements: dict[str, float],
) -> dict[str, Any]:
    """Build a single ``type=frame`` payload from one generator yield."""
    return {
        "type": "frame",
        "step": int(state["step"]),
        "sim_time_s": float(state.get("sim_time", state["step"])),
        "baseline": _translate_side(state["baseline"], phase_elapsed_s=baseline_phase_elapsed),
        "smart": _translate_side(state["smart"], phase_elapsed_s=smart_phase_elapsed),
        "decisions": int(state.get("decisions", 0)),
        "extensions": int(extensions),
        "api_available": bool(state.get("api_available", False)),
        "policy": str(state.get("policy", "")),
        "improvements": {
            "queue_reduction_pct": float(improvements["queue_reduction_pct"]),
            "delay_reduction_pct": float(improvements["delay_reduction_pct"]),
        },
    }


def _phase_elapsed(prev_phase: int, new_phase: int, prev_elapsed: float, dt: float) -> float:
    """Reset elapsed-in-phase counter when the TLS phase changes."""
    if new_phase != prev_phase:
        return 0.0
    return prev_elapsed + dt


async def _next_state(it: Iterator[dict[str, Any]]) -> dict[str, Any] | None:
    """Pull one step off the synchronous generator without blocking the loop."""
    def _take() -> dict[str, Any] | None:
        try:
            return next(it)
        except StopIteration:
            return None

    return await asyncio.to_thread(_take)


def _close_iter(it: Iterator[dict[str, Any]]) -> None:
    """Best-effort ``close()`` so TraCI ``finally`` block runs."""
    closer = getattr(it, "close", None)
    if closer is None:
        return
    try:
        closer()
    except Exception as exc:  # noqa: BLE001
        logger.debug("sim_stream: generator close raised: {}", exc)


def _build_iter(
    *,
    duration_s: int,
    policy: str,
    rush_hour: bool,
    api_url: str,
) -> Iterator[dict[str, Any]]:
    """Late import of ``iter_paired`` so ``sumolib``/``traci`` are optional."""
    from simulation.control.live import iter_paired  # noqa: PLC0415

    return iter_paired(
        duration_s=duration_s,
        api_url=api_url,
        rush_hour=rush_hour,
        policy=policy,
    )


async def stream_paired_sim(
    websocket: WebSocket,
    *,
    duration_s: int,
    policy: str,
    rush_hour: bool,
    api_url: str,
    playback_rate: float = 1.0,
) -> int:
    """Run ``iter_paired`` and push JSON frames to ``websocket``.

    Returns the number of frames sent. ``WebSocketDisconnect`` is propagated
    so the caller can log it; all other exceptions surface as an
    ``{"type": "error"}`` frame before being re-raised.
    """
    logger.info(
        "sim_stream: starting paired sim duration={}s policy={} rush_hour={} api={}",
        duration_s,
        policy,
        rush_hour,
        api_url,
    )

    sim_iter = await asyncio.to_thread(
        _build_iter,
        duration_s=duration_s,
        policy=policy,
        rush_hour=rush_hour,
        api_url=api_url,
    )

    total_steps = 0
    prev_baseline_phase = -1
    prev_smart_phase = -1
    baseline_phase_elapsed = 0.0
    smart_phase_elapsed = 0.0
    prev_sim_time = 0.0
    cum_baseline_queue = 0
    cum_smart_queue = 0
    cum_baseline_delay = 0.0
    cum_smart_delay = 0.0
    prev_decisions = 0
    extensions = 0

    # Real-time pacing. Without this the generator pumps frames as fast as
    # TraCI can step, which collapses ~3 min of sim into ~5 s of wall-clock.
    # We anchor wall_origin against the first frame's sim_time, then sleep
    # to keep wall_elapsed = (sim_elapsed / playback_rate). A non-positive
    # playback_rate disables pacing (used by tests).
    pace_enabled = playback_rate > 0
    wall_origin: float | None = None
    sim_origin: float | None = None

    try:
        while True:
            state = await _next_state(sim_iter)
            if state is None:
                break

            sim_time = float(state.get("sim_time", state["step"]))
            dt = max(sim_time - prev_sim_time, 0.0)
            prev_sim_time = sim_time

            baseline_phase = int(state["baseline"].get("phase", 0))
            smart_phase = int(state["smart"].get("phase", 0))
            baseline_phase_elapsed = _phase_elapsed(
                prev_baseline_phase, baseline_phase, baseline_phase_elapsed, dt
            )
            smart_phase_elapsed = _phase_elapsed(
                prev_smart_phase, smart_phase, smart_phase_elapsed, dt
            )
            prev_baseline_phase = baseline_phase
            prev_smart_phase = smart_phase

            baseline_queue = int(state["baseline"].get("queue_total", 0))
            smart_queue = int(state["smart"].get("queue_total", 0))
            cum_baseline_queue += baseline_queue
            cum_smart_queue += smart_queue
            # Delay-proxy = sum of squared queue (weighted by dt). Squaring
            # punishes prolonged queues — so two policies with the same total
            # queue-seconds but different temporal profiles get different
            # scores. Without the non-linearity this metric was algebraically
            # identical to queue_reduction_pct, defeating its purpose.
            effective_dt = dt if dt > 0 else 1.0
            cum_baseline_delay += (baseline_queue ** 2) * _DELAY_PROXY_WEIGHT_S * effective_dt
            cum_smart_delay += (smart_queue ** 2) * _DELAY_PROXY_WEIGHT_S * effective_dt

            decisions = int(state.get("decisions", 0))
            # Heuristic: every fresh decision on the smart side that coincides
            # with a phase-elapsed reset is treated as an "extension applied".
            if decisions > prev_decisions and smart_phase_elapsed == 0.0:
                extensions += 1
            prev_decisions = decisions

            queue_reduction_pct = 0.0
            if cum_baseline_queue > 0:
                queue_reduction_pct = (
                    (cum_baseline_queue - cum_smart_queue) / cum_baseline_queue * 100.0
                )
            delay_reduction_pct = 0.0
            if cum_baseline_delay > 0:
                delay_reduction_pct = (
                    (cum_baseline_delay - cum_smart_delay) / cum_baseline_delay * 100.0
                )

            frame = _frame_from_state(
                state,
                baseline_phase_elapsed=baseline_phase_elapsed,
                smart_phase_elapsed=smart_phase_elapsed,
                extensions=extensions,
                improvements={
                    "queue_reduction_pct": queue_reduction_pct,
                    "delay_reduction_pct": delay_reduction_pct,
                },
            )

            if websocket.client_state != WebSocketState.CONNECTED:
                logger.info("sim_stream: client gone, stopping at step {}", total_steps)
                break

            try:
                await websocket.send_json(frame)
            except WebSocketDisconnect:
                logger.info("sim_stream: disconnect during send at step {}", total_steps)
                raise
            total_steps += 1

            if not pace_enabled:
                await asyncio.sleep(0)
            elif wall_origin is None:
                wall_origin = time.monotonic()
                sim_origin = sim_time
                await asyncio.sleep(0)
            else:
                target_wall = wall_origin + (sim_time - (sim_origin or 0.0)) / playback_rate
                delay = target_wall - time.monotonic()
                # Always yield so heartbeats / disconnect detection can progress.
                await asyncio.sleep(max(0.0, delay))
    finally:
        await asyncio.to_thread(_close_iter, sim_iter)
        logger.info("sim_stream: terminated after {} frames", total_steps)

    return total_steps
