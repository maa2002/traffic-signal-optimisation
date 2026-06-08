"""CLI: 4-way policy comparison on a single SUMO scenario (TT-71).

Usage:
    python -m simulation.control.compare \
        [--policies fixed,naive,max-pressure,proportional] \
        [--api-url URL] [--rush-hour] [--out-dir reports/simulation/] \
        [--duration-s 3600]

If the FastAPI service is not reachable the prediction-driven policies
silently degrade to fixed-time-equivalent (see
:mod:`simulation.control.predict_driven`) so the script still exits 0
and produces partial artefacts.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")  # headless

import matplotlib.pyplot as plt  # noqa: E402
import requests  # noqa: E402
from loguru import logger  # noqa: E402

from simulation.control.baseline import run_baseline  # noqa: E402
from simulation.control.predict_driven import run_predict_driven  # noqa: E402
from simulation.scenario import build_scenario  # noqa: E402

REQUEST_TIMEOUT_S: float = 1.5

ALL_POLICIES: tuple[str, ...] = (
    "fixed",
    "naive",
    "max-pressure",
    "proportional",
    "predictive-max-pressure",
    "sotl",
)
DEFAULT_POLICIES: str = ",".join(ALL_POLICIES)

# Stable per-policy colour for the line plot.
_POLICY_COLOR: dict[str, str] = {
    "fixed": "#888888",
    "naive": "#4c72b0",
    "max-pressure": "#dd8452",
    "proportional": "#55a868",
    "predictive-max-pressure": "#c44e52",
    "sotl": "#8172b2",
}

# Canonical TT-68 metrics (kept for backwards-compat schema).
_CANONICAL_PLOT_METRICS: tuple[tuple[str, str], ...] = (
    ("avg_queue_length", "Avg queue (veh)"),
    ("total_delay_s", "Total delay (s)"),
    ("throughput_vehicles", "Throughput (veh)"),
    ("mean_speed_mps", "Mean speed (m/s)"),
)


def _api_reachable(api_url: str) -> bool:
    try:
        resp = requests.get(api_url.rstrip("/") + "/health", timeout=REQUEST_TIMEOUT_S)
        return resp.status_code == 200
    except requests.RequestException:
        return False


def _load_csv(path: Path) -> dict[str, list[float]]:
    cols: dict[str, list[float]] = {}
    with path.open() as f:
        reader = csv.DictReader(f)
        for row in reader:
            for k, v in row.items():
                cols.setdefault(k, []).append(float(v))
    return cols


def _improvement_pct(baseline: float, value: float, *, lower_is_better: bool) -> float:
    if baseline == 0:
        return 0.0
    delta = baseline - value if lower_is_better else value - baseline
    return float(delta / baseline * 100.0)


def _run_one_policy(
    policy: str,
    *,
    cfg: Path,
    out_csv: Path,
    api_url: str,
) -> dict[str, float]:
    """Dispatch one policy leg through the shared TraCI loop.

    ``fixed`` is the netconvert default program — it bypasses the
    prediction-driven loop entirely and runs :func:`run_baseline` for a
    pure fixed-time reference. Every other policy runs through
    :func:`run_predict_driven` with the appropriate ``policy=`` arg.
    """
    if policy == "fixed":
        return run_baseline(cfg, out_csv)
    return run_predict_driven(cfg, out_csv, api_url=api_url, policy=policy)


def _plot_4way_comparison(
    csvs: dict[str, Path],
    summaries: dict[str, dict[str, float]],
    out_png: Path,
) -> None:
    """2x2 figure: queue/throughput/delay over time + summary bar chart."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(2, 2, figsize=(13, 8.5))

    # Queue length over time
    ax = axes[0, 0]
    for policy, csv_path in csvs.items():
        if not csv_path.exists():
            continue
        data = _load_csv(csv_path)
        ax.plot(
            data["t"],
            data["queue"],
            label=policy,
            color=_POLICY_COLOR.get(policy, "C0"),
            linewidth=1.0,
        )
    ax.set_xlabel("sim time (s)")
    ax.set_ylabel("total halting vehicles")
    ax.set_title("Queue length")
    ax.legend()
    ax.grid(True, alpha=0.3)

    # Cumulative throughput
    ax = axes[0, 1]
    for policy, csv_path in csvs.items():
        if not csv_path.exists():
            continue
        data = _load_csv(csv_path)
        ax.plot(
            data["t"],
            data["cumulative_arrived"],
            label=policy,
            color=_POLICY_COLOR.get(policy, "C0"),
            linewidth=1.0,
        )
    ax.set_xlabel("sim time (s)")
    ax.set_ylabel("vehicles arrived")
    ax.set_title("Cumulative throughput")
    ax.legend()
    ax.grid(True, alpha=0.3)

    # Mean travel time (running)
    ax = axes[1, 0]
    for policy, csv_path in csvs.items():
        if not csv_path.exists():
            continue
        data = _load_csv(csv_path)
        ax.plot(
            data["t"],
            data["mean_travel_time"],
            label=policy,
            color=_POLICY_COLOR.get(policy, "C0"),
            linewidth=1.0,
        )
    ax.set_xlabel("sim time (s)")
    ax.set_ylabel("mean travel time (s)")
    ax.set_title("Mean delay (running)")
    ax.legend()
    ax.grid(True, alpha=0.3)

    # Summary bars (mean_queue / mean_delay / throughput)
    ax = axes[1, 1]
    metrics = ["mean_queue", "mean_delay", "throughput"]
    policies = list(summaries.keys())
    n = len(policies)
    width = 0.8 / max(n, 1)
    x = list(range(len(metrics)))
    for i, policy in enumerate(policies):
        vals = [float(summaries[policy].get(m, 0.0)) for m in metrics]
        offsets = [j + (i - (n - 1) / 2) * width for j in x]
        ax.bar(offsets, vals, width, label=policy, color=_POLICY_COLOR.get(policy, "C0"))
    ax.set_xticks(x)
    ax.set_xticklabels(metrics, rotation=15)
    ax.set_title("Summary")
    ax.legend()
    ax.grid(True, alpha=0.3, axis="y")

    fig.suptitle("4-way signal-control policy comparison")
    fig.tight_layout()
    fig.savefig(out_png, dpi=120)
    plt.close(fig)


def _canonical_from_legacy(
    summary: dict[str, float],
    csv_path: Path | None,
    *,
    controller: str,
    duration_s: int,
) -> dict[str, Any]:
    """Project legacy CSV+summary onto the canonical TT-68 shape."""
    canonical: dict[str, Any] = {
        "scenario": "intersection",
        "controller": controller,
        "duration_s": int(duration_s),
        "n_steps": 0,
        "avg_queue_length": float(summary.get("mean_queue", 0.0)),
        "total_delay_s": float(summary.get("mean_delay", 0.0) * summary.get("throughput", 0.0)),
        "throughput_vehicles": int(summary.get("throughput", 0.0)),
        "mean_speed_mps": 0.0,
        "phase_changes": int(summary.get("switches", 0.0)),
    }
    if csv_path is not None and csv_path.exists():
        cols = _load_csv(csv_path)
        if cols.get("t"):
            canonical["n_steps"] = len(cols["t"])
    return canonical


def _delta_pct(baseline: dict[str, Any], other: dict[str, Any]) -> dict[str, float]:
    """Percentage change baseline → other for each numeric metric."""
    delta: dict[str, float] = {}
    for key, value in baseline.items():
        comp = other.get(key)
        if isinstance(value, bool) or isinstance(comp, bool):
            continue
        if not isinstance(value, (int, float)) or not isinstance(comp, (int, float)):
            continue
        if value == 0:
            delta[key] = 0.0 if comp == 0 else float("inf")
        else:
            delta[key] = float((comp - value) / value * 100.0)
    return delta


def _improvement_dict(
    baseline: dict[str, float], other: dict[str, float]
) -> dict[str, float]:
    return {
        "mean_queue": _improvement_pct(
            baseline.get("mean_queue", 0.0),
            other.get("mean_queue", 0.0),
            lower_is_better=True,
        ),
        "mean_delay": _improvement_pct(
            baseline.get("mean_delay", 0.0),
            other.get("mean_delay", 0.0),
            lower_is_better=True,
        ),
        "throughput": _improvement_pct(
            baseline.get("throughput", 0.0),
            other.get("throughput", 0.0),
            lower_is_better=False,
        ),
    }


def _best_smart_policy(
    summaries: dict[str, dict[str, float]], *, exclude: str = "fixed"
) -> str | None:
    """Pick the smart policy with the lowest mean_queue (lower is better)."""
    candidates = {k: v for k, v in summaries.items() if k != exclude}
    if not candidates:
        return None
    return min(candidates, key=lambda k: candidates[k].get("mean_queue", float("inf")))


def compare(
    sumocfg: Path,
    api_url: str = "http://127.0.0.1:8000",
    duration_s: int = 3600,
    policies: tuple[str, ...] = ALL_POLICIES,
) -> dict[str, Any]:
    """Run the named policy legs on a pre-built scenario and emit artefacts.

    Writes:
      - ``reports/simulation/summary.json`` keyed by policy
      - ``reports/simulation/comparison.json`` (canonical TT-68 shape with
        ``baseline``/``predict_driven``/``delta_pct`` + a ``policies`` map)
      - ``reports/simulation/figures/comparison.png`` (4-way)
      - ``reports/simulation/comparison.png`` (backwards-compat copy)
    """
    sumocfg = Path(sumocfg)
    out_dir = Path("reports/simulation")
    figures_dir = out_dir / "figures"
    out_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)

    summaries: dict[str, dict[str, float]] = {}
    csvs: dict[str, Path] = {}
    for policy in policies:
        logger.info("compare(): running policy '{}'", policy)
        csv_path = out_dir / f"{policy}_metrics.csv"
        summaries[policy] = _run_one_policy(
            policy, cfg=sumocfg, out_csv=csv_path, api_url=api_url
        )
        csvs[policy] = csv_path

    # 4-way figure (saved twice — once under figures/, once at top level for
    # dashboard backwards compat).
    figure_path = figures_dir / "comparison.png"
    _plot_4way_comparison(csvs, summaries, figure_path)
    _plot_4way_comparison(csvs, summaries, out_dir / "comparison.png")

    # Per-policy improvement vs fixed-time.
    improvement: dict[str, dict[str, float]] = {}
    if "fixed" in summaries:
        fixed_summary = summaries["fixed"]
        for policy, summary in summaries.items():
            if policy == "fixed":
                continue
            improvement[policy] = _improvement_dict(fixed_summary, summary)

    # summary.json — TT-71 canonical (per-policy).
    summary_payload: dict[str, Any] = dict(summaries)
    summary_payload["improvement_pct_vs_fixed"] = improvement
    (out_dir / "summary.json").write_text(json.dumps(summary_payload, indent=2))

    # comparison.json — backwards-compat dashboard schema.
    baseline_canonical: dict[str, Any] = {}
    if "fixed" in summaries:
        baseline_canonical = _canonical_from_legacy(
            summaries["fixed"],
            csvs.get("fixed"),
            controller="fixed-time",
            duration_s=duration_s,
        )
    predict_canonical: dict[str, Any] = {}
    best_smart = _best_smart_policy(summaries, exclude="fixed")
    if best_smart is not None:
        predict_canonical = _canonical_from_legacy(
            summaries[best_smart],
            csvs.get(best_smart),
            controller=best_smart,
            duration_s=duration_s,
        )
    policies_canonical: dict[str, dict[str, Any]] = {}
    for policy, summary in summaries.items():
        policies_canonical[policy] = _canonical_from_legacy(
            summary, csvs.get(policy), controller=policy, duration_s=duration_s
        )

    comparison_payload: dict[str, Any] = {
        "baseline": baseline_canonical,
        "predict_driven": predict_canonical,
        "delta_pct": (
            _delta_pct(baseline_canonical, predict_canonical) if predict_canonical else {}
        ),
        "policies": policies_canonical,
    }
    (out_dir / "comparison.json").write_text(json.dumps(comparison_payload, indent=2))
    logger.info("compare(): wrote {}", out_dir / "summary.json")
    logger.info("compare(): wrote {}", out_dir / "comparison.json")
    return summary_payload


def _parse_policies(arg: str) -> tuple[str, ...]:
    parts = [p.strip() for p in arg.split(",") if p.strip()]
    unknown = [p for p in parts if p not in ALL_POLICIES]
    if unknown:
        raise argparse.ArgumentTypeError(
            f"unknown policies: {unknown}. Allowed: {list(ALL_POLICIES)}"
        )
    if not parts:
        raise argparse.ArgumentTypeError("--policies must list at least one policy")
    return tuple(parts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a multi-policy comparison.")
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--rush-hour", action="store_true")
    parser.add_argument("--out-dir", type=Path, default=Path("reports/simulation"))
    parser.add_argument("--duration-s", type=int, default=3600)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--policies",
        type=_parse_policies,
        default=tuple(ALL_POLICIES),
        help="Comma-separated policies (default: all four).",
    )
    args = parser.parse_args(argv)

    random.seed(args.seed)

    out_dir: Path = args.out_dir
    figures_dir = out_dir / "figures"
    out_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    scenario_dir = Path("simulation/runs") / f"compare-{timestamp}"
    paths = build_scenario(
        scenario_dir,
        seed=args.seed,
        duration_s=args.duration_s,
        rush_hour=args.rush_hour,
    )
    logger.info("scenario built at {}", scenario_dir)

    api_url: str = args.api_url
    if not _api_reachable(api_url) and any(p != "fixed" for p in args.policies):
        logger.warning(
            "API not reachable at {} — smart policies will degrade to fixed-time-equivalent.",
            api_url,
        )

    summaries: dict[str, dict[str, float]] = {}
    csvs: dict[str, Path] = {}
    for policy in args.policies:
        logger.info("running policy '{}'", policy)
        csv_path = out_dir / f"{policy}_metrics.csv"
        summaries[policy] = _run_one_policy(
            policy, cfg=paths["cfg"], out_csv=csv_path, api_url=api_url
        )
        csvs[policy] = csv_path

    figure_path = figures_dir / "comparison.png"
    _plot_4way_comparison(csvs, summaries, figure_path)
    _plot_4way_comparison(csvs, summaries, out_dir / "comparison.png")
    logger.info("figure saved to {}", figure_path)

    improvement: dict[str, dict[str, float]] = {}
    if "fixed" in summaries:
        fixed_summary = summaries["fixed"]
        for policy, summary in summaries.items():
            if policy == "fixed":
                continue
            improvement[policy] = _improvement_dict(fixed_summary, summary)

    summary_payload: dict[str, Any] = dict(summaries)
    summary_payload["improvement_pct_vs_fixed"] = improvement
    summary_payload["scenario"] = {
        "duration_s": args.duration_s,
        "rush_hour": args.rush_hour,
        "seed": args.seed,
        "scenario_dir": str(scenario_dir),
        "policies": list(args.policies),
    }

    summary_path = out_dir / "summary.json"
    summary_path.write_text(json.dumps(summary_payload, indent=2))
    logger.info("summary written to {}", summary_path)

    # Backwards-compat comparison.json (dashboard schema).
    baseline_canonical: dict[str, Any] = {}
    if "fixed" in summaries:
        baseline_canonical = _canonical_from_legacy(
            summaries["fixed"],
            csvs.get("fixed"),
            controller="fixed-time",
            duration_s=args.duration_s,
        )
    best_smart = _best_smart_policy(summaries, exclude="fixed")
    predict_canonical: dict[str, Any] = {}
    if best_smart is not None:
        predict_canonical = _canonical_from_legacy(
            summaries[best_smart],
            csvs.get(best_smart),
            controller=best_smart,
            duration_s=args.duration_s,
        )
    policies_canonical = {
        policy: _canonical_from_legacy(
            summary, csvs.get(policy), controller=policy, duration_s=args.duration_s
        )
        for policy, summary in summaries.items()
    }
    comparison_payload: dict[str, Any] = {
        "baseline": baseline_canonical,
        "predict_driven": predict_canonical,
        "delta_pct": (
            _delta_pct(baseline_canonical, predict_canonical) if predict_canonical else {}
        ),
        "policies": policies_canonical,
    }
    (out_dir / "comparison.json").write_text(json.dumps(comparison_payload, indent=2))

    for policy, summary in summaries.items():
        logger.info(
            "{:>14s}: mean_queue={:.2f} mean_delay={:.2f}s throughput={:.0f}",
            policy,
            summary.get("mean_queue", 0.0),
            summary.get("mean_delay", 0.0),
            summary.get("throughput", 0.0),
        )
    for policy, imp in improvement.items():
        logger.info("improvement_pct_vs_fixed[{}]: {}", policy, imp)

    return 0


if __name__ == "__main__":
    sys.exit(main())
