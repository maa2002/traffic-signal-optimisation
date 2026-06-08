# simulation/

Adaptive-signal experiment harness sitting on top of the PeMS congestion
prediction service. Sprint 3 work, split across three tickets:

| Ticket | Owner   | Module                       | Status |
|--------|---------|------------------------------|--------|
| TT-67  | Aamir   | `simulation/scenario.py`     | this PR |
| TT-68  | Marinto | `simulation/control/*.py`    | downstream |
| TT-69  | Rithvik | dashboard tab                | downstream |

## What's here

`simulation/scenario.py` programmatically generates a tiny SUMO scenario —
a single signalised 4-way intersection with stub approaches on N/S/E/W. No
XML is committed; everything is regenerated under `simulation/runs/`
(gitignored).

## Quick start

Install the extras (already part of `.[dev]`):

```bash
pip install -e ".[simulation]"
```

Generate the default scenario:

```bash
make simulate
# or:
python -m simulation.scenario --out simulation/runs/scenario-default/
```

That prints the generated `.sumocfg` path. Flags:

- `--out PATH` — output directory (default `simulation/runs/scenario-default/`)
- `--seed INT` — passed to `netgenerate` (default `42`)
- `--duration INT` — simulation end time in seconds (default `3600`)
- `--no-rush-hour` — disable the 1200-2400s N/S flow spike

## Programmatic use

```python
from pathlib import Path
from simulation.scenario import build_scenario

paths = build_scenario(Path("simulation/runs/exp01"), seed=7, duration_s=1800)
# paths == {"net": ..., "rou": ..., "cfg": ...}
```

The function is idempotent — re-running clobbers prior artefacts.

## Hook for TT-68 (TraCI control loop)

Downstream `simulation/control/*.py` will:

1. Call `build_scenario(out_dir)` to materialise the scenario files.
2. Start SUMO via `traci.start([sumolib.checkBinary("sumo"), "-c", str(paths["cfg"]), ...])`.
3. Drive the central traffic light (`tls_id == "A0"`) using
   `traci.trafficlight.setPhase` / `setRedYellowGreenState`, conditioned on
   queue length readings (`traci.lane.getLastStepHaltingNumber`) and the
   FastAPI congestion forecast served by `src.serving.app`.

The contract from this module is the dict returned by `build_scenario` —
do not change its signature or key names without coordinating with TT-68.

## Network shape

`netgenerate --grid --grid.number 1 --grid.attach-length 200` produces:

- Central junction `A0` (signalised via `--tls.set A0`).
- Four peripheral nodes `top0`, `bottom0`, `left0`, `right0` (priority).
- Approach edges: `top0A0`, `bottom0A0`, `left0A0`, `right0A0`.
- Exit edges: `A0top0`, `A0bottom0`, `A0left0`, `A0right0`.

Flows in `intersection.rou.xml` are straight-through movements (N->S, S->N,
E->W, W->E). `rush_hour=True` triples the N/S corridor between t=1200s and
t=2400s as an AM-peak proxy.
