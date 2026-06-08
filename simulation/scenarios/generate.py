"""SUMO scenario generator for the tupletrouble-traffic adaptive-signal experiments.

This is the shared interface consumed by the Marinto (control loop) and Rithvik
(API integration) streams. The contract is intentionally narrow:

    build_scenario(out_dir: Path, demand: dict | None = None) -> Path

It produces a single 4-way signalised intersection (1x1 grid with stub
approaches via ``netgenerate --grid.attach-length``) plus flow-based routes on
every approach. The default demand profile is a low base (~200 veh/h per
approach) with a rush-hour spike on the N/S corridor between sim time 1200s
and 2400s (~900 veh/h). Re-running overwrites the target dir cleanly.

The function returns the path to the ``.sumocfg`` so callers can hand it
straight to ``traci.start([sumo, "-c", cfg, ...])``.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from loguru import logger

# SUMO ships under the venv site-packages on this project. The harness sets
# SUMO_HOME externally; if it isn't set we fall back to the venv install so
# ``sumolib.checkBinary`` works under both shells and CI.
_VENV_SUMO = Path(__file__).resolve().parents[2] / ".venv" / "Lib" / "site-packages" / "sumo"
if "SUMO_HOME" not in os.environ and _VENV_SUMO.exists():
    os.environ["SUMO_HOME"] = str(_VENV_SUMO)

# Edge IDs produced by ``netgenerate --grid --grid.number 1
# --grid.attach-length 200 --tls.set A0``. The centre node ``A0`` is the
# signalised 4-way intersection; the four outer stub junctions
# (``top0``, ``bottom0``, ``left0``, ``right0``) act as sources/sinks.
# Each entry is (inbound edge into A0, outbound through-edge out of A0).
APPROACHES: dict[str, tuple[str, str]] = {
    "N": ("top0A0", "A0bottom0"),
    "S": ("bottom0A0", "A0top0"),
    "E": ("right0A0", "A0left0"),
    "W": ("left0A0", "A0right0"),
}

# Signalised junction ID. Exposed for the downstream TraCI control loop.
TLS_ID = "A0"

DEFAULT_DEMAND: dict = {
    "duration_s": 3600,
    "step_length": 1.0,
    "base_vph": 200,
    "peak_vph": 900,
    "peak_start_s": 1200,
    "peak_end_s": 2400,
    "peak_directions": ["N", "S"],
    "seed": 42,
}


def _find_netgenerate() -> str:
    """Locate the ``netgenerate`` binary.

    Prefer ``SUMO_HOME/bin/netgenerate``; fall back to ``shutil.which``.
    """
    sumo_home = os.environ.get("SUMO_HOME")
    if sumo_home:
        candidate = Path(sumo_home) / "bin" / "netgenerate.exe"
        if not candidate.exists():
            candidate = Path(sumo_home) / "bin" / "netgenerate"
        if candidate.exists():
            return str(candidate)

    found = shutil.which("netgenerate")
    if found:
        return found

    raise FileNotFoundError(
        'netgenerate binary not found. Install via `pip install -e ".[simulation]"` '
        "or set SUMO_HOME to a SUMO install."
    )


def _run(cmd: list[str]) -> None:
    """Run a subprocess, logging stdout/stderr on failure."""
    logger.debug("running: {}", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error("command failed ({}): {}", result.returncode, " ".join(cmd))
        logger.error("stdout: {}", result.stdout)
        logger.error("stderr: {}", result.stderr)
        raise RuntimeError(f"subprocess failed: {cmd[0]}")


def _generate_net(net_path: Path, *, seed: int) -> None:
    """Generate a 1x1 grid net with a signalised central junction.

    ``--grid.number 1`` alone is rejected by netgenerate; ``--grid.attach-length``
    adds the four stub approach edges that make a usable single-junction
    scenario. ``--tls.set A0`` forces the central node to be signalised.
    """
    netgenerate = _find_netgenerate()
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
        TLS_ID,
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


def _flow_xml(
    flow_id: str,
    from_edge: str,
    to_edge: str,
    begin: int,
    end: int,
    vph: int,
) -> str:
    return (
        f'    <flow id="{flow_id}" type="car" from="{from_edge}" to="{to_edge}" '
        f'begin="{begin}" end="{end}" vehsPerHour="{vph}" '
        f'departLane="best" departSpeed="max"/>'
    )


def _write_routes(rou_path: Path, demand: dict) -> None:
    """Write flow definitions on all four approaches based on the demand dict."""
    duration_s: int = int(demand["duration_s"])
    base_vph: int = int(demand["base_vph"])
    peak_vph: int = int(demand["peak_vph"])
    peak_start: int = int(demand["peak_start_s"])
    peak_end: int = min(int(demand["peak_end_s"]), duration_s)
    peak_dirs: list[str] = list(demand.get("peak_directions") or [])

    flows: list[str] = []

    # Base flow on every approach for the full simulation.
    for direction, (from_edge, to_edge) in APPROACHES.items():
        flows.append(
            _flow_xml(
                flow_id=f"{direction.lower()}_base",
                from_edge=from_edge,
                to_edge=to_edge,
                begin=0,
                end=duration_s,
                vph=base_vph,
            )
        )

    # Additive spike on configured directions during the rush-hour window.
    extra = max(peak_vph - base_vph, 0)
    if extra and peak_end > peak_start:
        for direction in peak_dirs:
            if direction not in APPROACHES:
                logger.warning("unknown peak direction {!r}, skipping", direction)
                continue
            from_edge, to_edge = APPROACHES[direction]
            flows.append(
                _flow_xml(
                    flow_id=f"{direction.lower()}_peak",
                    from_edge=from_edge,
                    to_edge=to_edge,
                    begin=peak_start,
                    end=peak_end,
                    vph=extra,
                )
            )

    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<routes>\n"
        '    <vType id="car" accel="2.6" decel="4.5" sigma="0.5" length="5.0" '
        'minGap="2.5" maxSpeed="13.9" guiShape="passenger"/>\n' + "\n".join(flows) + "\n</routes>\n"
    )
    rou_path.write_text(xml, encoding="utf-8")


def _write_sumocfg(
    cfg_path: Path,
    *,
    net_path: Path,
    rou_path: Path,
    duration_s: int,
    step_length: float,
) -> None:
    """Write the SUMO config wiring net + routes."""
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
        f'        <step-length value="{step_length}"/>\n'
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


def build_scenario(out_dir: Path, demand: dict | None = None) -> Path:
    """Generate SUMO scenario files in ``out_dir`` and return the ``.sumocfg``.

    Args:
        out_dir: Directory to write the ``.net.xml``, ``.rou.xml``, ``.sumocfg``.
            Created if missing. Existing scenario files are overwritten.
        demand: Optional override for the demand profile. Recognised keys::

                duration_s        # int seconds, default 3600
                step_length       # float seconds, default 1.0
                base_vph          # int veh/h per approach, default 200
                peak_vph          # int veh/h during spike, default 900
                peak_start_s      # int sim time start, default 1200
                peak_end_s        # int sim time end, default 2400
                peak_directions   # list[str] of {N,S,E,W}, default ["N","S"]
                seed              # int RNG seed for netgenerate, default 42

            Unset keys fall back to ``DEFAULT_DEMAND``.

    Returns:
        Absolute path to ``out_dir / "intersection.sumocfg"``.
    """
    merged: dict = {**DEFAULT_DEMAND, **(demand or {})}

    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    net_path = out_dir / "intersection.net.xml"
    rou_path = out_dir / "intersection.rou.xml"
    cfg_path = out_dir / "intersection.sumocfg"

    # Idempotent: clobber prior artefacts before regenerating.
    for p in (net_path, rou_path, cfg_path):
        p.unlink(missing_ok=True)

    logger.info("generating SUMO net at {}", net_path)
    _generate_net(net_path, seed=int(merged["seed"]))

    logger.info(
        "writing routes (base={} vph, peak={} vph @ {}-{}s, dirs={})",
        merged["base_vph"],
        merged["peak_vph"],
        merged["peak_start_s"],
        merged["peak_end_s"],
        merged["peak_directions"],
    )
    _write_routes(rou_path, merged)

    logger.info("writing sumocfg at {}", cfg_path)
    _write_sumocfg(
        cfg_path,
        net_path=net_path,
        rou_path=rou_path,
        duration_s=int(merged["duration_s"]),
        step_length=float(merged["step_length"]),
    )

    return cfg_path
