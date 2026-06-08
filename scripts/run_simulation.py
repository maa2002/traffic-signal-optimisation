"""TT-68 CLI: build scenario, run baseline + predict-driven, print metrics.

Usage::

    python scripts/run_simulation.py --duration 3600 --api-url http://127.0.0.1:8000

A short ``--duration 300`` run is the canonical smoke test. The scenario is
generated via :func:`simulation.scenario.build_scenario`, run through
:func:`simulation.control.compare.compare`, and the resulting canonical metric
dicts are echoed to stdout for at-a-glance comparison.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

# Resolve project root so the script also runs from outside the repo.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from loguru import logger  # noqa: E402

from simulation.control.compare import compare  # noqa: E402
from simulation.scenario import build_scenario  # noqa: E402


def _ensure_sumo_home() -> None:
    """Make libsumo/traci importable on the shared venv layout."""
    if os.environ.get("SUMO_HOME"):
        return
    candidate = Path(sys.prefix) / "Lib" / "site-packages" / "sumo"
    if candidate.exists():
        os.environ["SUMO_HOME"] = str(candidate)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="TT-68 SUMO comparison CLI")
    parser.add_argument("--duration", type=int, default=3600, help="Sim seconds")
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--rush-hour", action="store_true", default=True)
    parser.add_argument(
        "--no-rush-hour", dest="rush_hour", action="store_false", help="Disable rush-hour demand"
    )
    parser.add_argument(
        "--sumocfg",
        type=Path,
        default=None,
        help="Reuse an existing .sumocfg instead of regenerating",
    )
    return parser


def _print_metric_row(name: str, metrics: dict) -> None:
    if not metrics:
        print(f"{name:<16} (skipped)")
        return
    print(
        f"{name:<16} queue={metrics.get('avg_queue_length', 0):6.2f}  "
        f"delay={metrics.get('total_delay_s', 0):8.0f}s  "
        f"throughput={metrics.get('throughput_vehicles', 0):5d}  "
        f"mean_speed={metrics.get('mean_speed_mps', 0):5.2f} m/s  "
        f"phase_changes={metrics.get('phase_changes', 0):4d}"
    )


def main(argv: list[str] | None = None) -> int:
    _ensure_sumo_home()
    args = _build_parser().parse_args(argv)

    sumocfg = args.sumocfg
    if sumocfg is None:
        timestamp = datetime.now().strftime("%Y%m%dT%H%M%S")
        scenario_dir = PROJECT_ROOT / "simulation" / "runs" / f"run-{timestamp}"
        paths = build_scenario(
            scenario_dir,
            seed=args.seed,
            duration_s=args.duration,
            rush_hour=args.rush_hour,
        )
        sumocfg = paths["cfg"]
        logger.info("scenario built at {}", scenario_dir)

    result = compare(sumocfg, api_url=args.api_url, duration_s=args.duration)

    print()
    print("=" * 78)
    print(f"TT-68 comparison ({args.duration}s, scenario={sumocfg})")
    print("=" * 78)
    _print_metric_row("baseline", result.get("baseline", {}))
    _print_metric_row("predict-driven", result.get("predict_driven", {}))
    delta = result.get("delta_pct", {})
    if delta:
        print()
        print("Delta (predict-driven vs baseline):")
        for key in (
            "avg_queue_length",
            "total_delay_s",
            "throughput_vehicles",
            "mean_speed_mps",
            "phase_changes",
        ):
            if key in delta:
                print(f"  {key:<22} {delta[key]:+7.2f}%")
    else:
        print("\n(predict-driven leg skipped — see logs)")
    print("=" * 78)
    return 0


if __name__ == "__main__":
    sys.exit(main())
