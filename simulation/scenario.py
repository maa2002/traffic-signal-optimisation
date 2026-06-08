"""SUMO scenario builder for the tupletrouble-traffic adaptive-signal experiments.

Generates a tiny 4-way signalised intersection (grid-of-1) programmatically using
``netgenerate``, plus a flow-based ``.rou.xml`` and a wiring ``.sumocfg``. No XML
is committed; everything is regenerated on demand under ``simulation/runs/``.

The downstream TraCI control loop (TT-68, ``simulation/control/*.py``) consumes
the returned ``.sumocfg`` path via ``traci.start([sumo, "-c", cfg, ...])``.
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from loguru import logger
from sumolib import checkBinary

# Edge IDs produced by `netgenerate --grid --grid.number 1`. With a single
# junction "A0" at the centre and four outer junctions one per compass point,
# the approach edges (outside -> centre) and exit edges (centre -> outside) are:
APPROACHES = {
    "N": ("top0A0", "A0bottom0"),  # north approach, continues to south exit
    "S": ("bottom0A0", "A0top0"),
    "E": ("right0A0", "A0left0"),
    "W": ("left0A0", "A0right0"),
}


def _run(cmd: list[str]) -> None:
    """Run a subprocess, log on failure."""
    logger.debug("running: {}", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error("command failed ({}): {}", result.returncode, " ".join(cmd))
        logger.error("stdout: {}", result.stdout)
        logger.error("stderr: {}", result.stderr)
        raise RuntimeError(f"subprocess failed: {cmd[0]}")


def _generate_net(net_path: Path, *, seed: int) -> None:
    """Generate a 1x1 grid net with a signalised central junction.

    ``netgenerate --grid --grid.number 1`` alone is rejected ("at least 2
    nodes per direction"); ``--grid.attach-length`` adds the four stub
    approach edges that make a usable single-junction scenario.
    ``--tls.set A0`` forces the central node to be signalised (peripheral
    nodes default to priority, which is fine — they're just sources/sinks).
    """
    netgenerate = checkBinary("netgenerate")
    cmd = [
        netgenerate,
        "--grid",
        "--grid.number",
        "1",
        "--grid.length",
        "200",
        "--grid.attach-length",
        "200",
        "--default.lanenumber",
        "1",
        "--tls.set",
        "A0",
        "--tls.default-type",
        "static",
        "--no-turnarounds",
        "true",
        "--seed",
        str(seed),
        "--output-file",
        str(net_path),
    ]
    _run(cmd)


def _write_routes(rou_path: Path, *, duration_s: int, rush_hour: bool) -> None:
    """Write flow definitions on the four approaches.

    Demand is calibrated so a fixed-time signal queues from the first cycle —
    otherwise the demo has nothing to optimise. The N/S corridor runs near
    saturation (≈ 1000 veh/h) so vehicles can't all clear during a 30 s green;
    E/W runs at ~600 veh/h (light enough to pass during its green window).
    When ``rush_hour=True`` the N/S corridor spikes to ~1500 veh/h from t=45 s
    so the imbalance kicks in inside the demo's wall-clock window. Also emits
    a small share of trucks (12 m) on each corridor for visual variety.
    """
    ns_base = 1000  # near single-lane saturation flow
    ew_base = 600
    ns_peak = 1500
    truck_share = 0.10  # 10 % trucks on each flow

    spike_start = 45 if rush_hour else duration_s + 1  # disable if not rush
    spike_end = duration_s

    def _flow(
        fid: str, kind: str, from_edge: str, to_edge: str, begin: int, end: int, vph: float
    ) -> str:
        return (
            f'    <flow id="{fid}" type="{kind}" from="{from_edge}" to="{to_edge}" '
            f'begin="{begin}" end="{end}" vehsPerHour="{vph:.1f}" departLane="best" '
            f'departSpeed="max"/>'
        )

    corridors = [
        ("ns", APPROACHES["N"][0], APPROACHES["N"][1], ns_base),
        ("sn", APPROACHES["S"][0], APPROACHES["S"][1], ns_base),
        ("ew", APPROACHES["E"][0], APPROACHES["E"][1], ew_base),
        ("we", APPROACHES["W"][0], APPROACHES["W"][1], ew_base),
    ]

    flows: list[str] = []
    for fid, from_e, to_e, vph in corridors:
        car_vph = vph * (1.0 - truck_share)
        truck_vph = vph * truck_share
        flows.append(_flow(f"{fid}_car", "car", from_e, to_e, 0, duration_s, car_vph))
        flows.append(_flow(f"{fid}_trk", "truck", from_e, to_e, 0, duration_s, truck_vph))

    if rush_hour and spike_end > spike_start:
        # Additional N-S flow during the peak window — asymmetric demand makes
        # the smart controllers' value obvious.
        for fid, from_e, to_e in (
            ("ns_peak", APPROACHES["N"][0], APPROACHES["N"][1]),
            ("sn_peak", APPROACHES["S"][0], APPROACHES["S"][1]),
        ):
            extra = ns_peak - ns_base
            flows.append(_flow(fid, "car", from_e, to_e, spike_start, spike_end, extra))

    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<routes>\n"
        '    <vType id="car" accel="2.6" decel="4.5" sigma="0.5" length="5.0" '
        'minGap="2.5" maxSpeed="13.9" guiShape="passenger" color="1,0.7,0.2"/>\n'
        '    <vType id="truck" accel="1.2" decel="3.5" sigma="0.5" length="12.0" '
        'minGap="3.0" maxSpeed="11.0" guiShape="truck" color="0.4,0.8,1.0" vClass="truck"/>\n'
        + "\n".join(flows)
        + "\n</routes>\n"
    )
    rou_path.write_text(xml, encoding="utf-8")


def _write_sumocfg(
    cfg_path: Path,
    *,
    net_path: Path,
    rou_path: Path,
    duration_s: int,
) -> None:
    """Write the SUMO config that wires the net and routes together."""
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<configuration>\n"
        "    <input>\n"
        f'        <net-file value="{net_path.name}"/>\n'
        f'        <route-files value="{rou_path.name}"/>\n'
        "    </input>\n"
        "    <time>\n"
        '        <begin value="0"/>\n'
        f'        <end value="{duration_s}"/>\n'
        '        <step-length value="1.0"/>\n'
        "    </time>\n"
        "    <processing>\n"
        '        <time-to-teleport value="-1"/>\n'
        "    </processing>\n"
        "    <report>\n"
        '        <no-step-log value="true"/>\n'
        "    </report>\n"
        "</configuration>\n"
    )
    cfg_path.write_text(xml, encoding="utf-8")


def build_scenario(
    out_dir: Path,
    *,
    seed: int = 42,
    duration_s: int = 3600,
    rush_hour: bool = True,
) -> dict[str, Path]:
    """Generate a SUMO scenario in ``out_dir`` and return the file paths.

    Args:
        out_dir: Directory to write the ``.net.xml``, ``.rou.xml``, ``.sumocfg``.
            Created if missing. Existing files in it are overwritten.
        seed: RNG seed forwarded to ``netgenerate``.
        duration_s: Simulation end time in seconds.
        rush_hour: If True, triple the N/S flow between t=1200s and t=2400s.

    Returns:
        Mapping with keys ``"net"``, ``"rou"``, ``"cfg"`` to absolute paths.
    """
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    net_path = out_dir / "intersection.net.xml"
    rou_path = out_dir / "intersection.rou.xml"
    cfg_path = out_dir / "intersection.sumocfg"

    # Idempotent: clobber any prior artefacts before regenerating.
    for p in (net_path, rou_path, cfg_path):
        p.unlink(missing_ok=True)

    logger.info("generating SUMO net at {}", net_path)
    _generate_net(net_path, seed=seed)

    logger.info("writing routes (rush_hour={}, duration={}s)", rush_hour, duration_s)
    _write_routes(rou_path, duration_s=duration_s, rush_hour=rush_hour)

    logger.info("writing sumocfg at {}", cfg_path)
    _write_sumocfg(cfg_path, net_path=net_path, rou_path=rou_path, duration_s=duration_s)

    return {"net": net_path, "rou": rou_path, "cfg": cfg_path}


def _default_out_dir() -> Path:
    """``simulation/runs/scenario-default/`` relative to the repo root."""
    return Path(__file__).resolve().parent / "runs" / "scenario-default"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate a SUMO scenario.")
    parser.add_argument(
        "--out",
        type=Path,
        default=_default_out_dir(),
        help="Output directory for net/rou/cfg files.",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--duration", type=int, default=3600, help="Simulation end time (s).")
    parser.add_argument(
        "--no-rush-hour",
        action="store_true",
        help="Disable the 1200-2400s N/S flow spike.",
    )
    args = parser.parse_args(argv)

    paths = build_scenario(
        args.out,
        seed=args.seed,
        duration_s=args.duration,
        rush_hour=not args.no_rush_hour,
    )
    print(paths["cfg"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
