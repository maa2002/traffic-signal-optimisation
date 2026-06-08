"""Fixed-time baseline runner.

Runs the SUMO scenario with whatever default signal program ``netconvert``
produced (no TraCI signal adjustments) and records per-second metrics:
total halting count across approach lanes, mean travel time of completed
vehicles, and cumulative throughput. Saved to CSV for downstream comparison.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable
from pathlib import Path

import sumolib
import traci
from loguru import logger


def _approach_lanes(tls_id: str) -> list[str]:
    """Return controlled (incoming) lane IDs for the given TLS, deduplicated."""
    lanes = traci.trafficlight.getControlledLanes(tls_id)
    seen: set[str] = set()
    out: list[str] = []
    for lane in lanes:
        if lane not in seen:
            seen.add(lane)
            out.append(lane)
    return out


def _sum_halting(lanes: Iterable[str]) -> int:
    return sum(traci.lane.getLastStepHaltingNumber(lane) for lane in lanes)


def _summary(
    rows: list[dict[str, float]], total_travel_time: float, completed: int
) -> dict[str, float]:
    if not rows:
        return {"mean_queue": 0.0, "mean_delay": 0.0, "throughput": 0.0}
    mean_queue = sum(r["queue"] for r in rows) / len(rows)
    throughput = float(rows[-1]["cumulative_arrived"])
    mean_delay = (total_travel_time / completed) if completed > 0 else 0.0
    return {
        "mean_queue": float(mean_queue),
        "mean_delay": float(mean_delay),
        "throughput": throughput,
    }


def run_baseline(cfg_path: Path, out_csv: Path) -> dict[str, float]:
    """Run the scenario under default fixed-time TLS control.

    Parameters
    ----------
    cfg_path:
        Path to a ``.sumocfg``.
    out_csv:
        Where to write the per-second metrics CSV.

    Returns
    -------
    Summary dict with keys ``mean_queue``, ``mean_delay``, ``throughput``.
    """
    out_csv = Path(out_csv)
    out_csv.parent.mkdir(parents=True, exist_ok=True)

    sumo_bin = sumolib.checkBinary("sumo")
    traci.start([sumo_bin, "-c", str(cfg_path), "--no-step-log", "--no-warnings"])

    rows: list[dict[str, float]] = []
    cumulative_arrived = 0
    cumulative_departed = 0
    entry_times: dict[str, float] = {}
    total_travel_time = 0.0
    completed = 0

    try:
        tls_ids = traci.trafficlight.getIDList()
        if not tls_ids:
            logger.warning("No traffic light in scenario — baseline degenerate.")
            return {"mean_queue": 0.0, "mean_delay": 0.0, "throughput": 0.0}
        tls_id = tls_ids[0]
        lanes = _approach_lanes(tls_id)
        logger.info("baseline: TLS={} approach_lanes={}", tls_id, len(lanes))

        while traci.simulation.getMinExpectedNumber() > 0:
            traci.simulationStep()
            t = traci.simulation.getTime()

            for vid in traci.simulation.getDepartedIDList():
                entry_times[vid] = t
            cumulative_departed += traci.simulation.getDepartedNumber()

            for vid in traci.simulation.getArrivedIDList():
                if vid in entry_times:
                    total_travel_time += t - entry_times.pop(vid)
                    completed += 1
            cumulative_arrived += traci.simulation.getArrivedNumber()

            queue = _sum_halting(lanes)
            mean_delay_so_far = (total_travel_time / completed) if completed > 0 else 0.0
            rows.append(
                {
                    "t": t,
                    "queue": queue,
                    "cumulative_arrived": cumulative_arrived,
                    "cumulative_departed": cumulative_departed,
                    "mean_travel_time": mean_delay_so_far,
                }
            )
    finally:
        traci.close()

    with out_csv.open("w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "t",
                "queue",
                "cumulative_arrived",
                "cumulative_departed",
                "mean_travel_time",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    summary = _summary(rows, total_travel_time, completed)
    logger.info(
        "baseline done: mean_queue={:.2f} mean_delay={:.2f}s throughput={:.0f}",
        summary["mean_queue"],
        summary["mean_delay"],
        summary["throughput"],
    )
    return summary
