# SUMO simulation runbook (TT-67/68/69)

This runbook covers the SUMO-based traffic-signal experiments. The simulation
harness drives a single 4-way signalised intersection from either a fixed-time
baseline or the prediction service, and writes per-step metrics under
`reports/simulation/`.

## Install

The simulation deps live behind an optional extra so a fresh clone stays lean:

```bash
pip install -e ".[simulation]"
```

That pulls `eclipse-sumo`, `traci`, and `libsumo` (all >=1.26). The SUMO
binaries (`sumo`, `sumo-gui`, `netgenerate`, etc.) are installed into
`.venv/Lib/site-packages/sumo/bin/` on Windows and
`.venv/lib/python3.*/site-packages/sumo/bin/` on Linux/macOS.

Before invoking `traci` / `sumolib` set `SUMO_HOME` to the install root:

```bash
# Windows (PowerShell)
$env:SUMO_HOME = "$PWD\.venv\Lib\site-packages\sumo"

# bash / WSL
export SUMO_HOME="$PWD/.venv/lib/python3.11/site-packages/sumo"
```

`simulation.scenarios.generate` auto-detects the venv install and sets
`SUMO_HOME` itself if you forget, but the control loops (`traci.start(...)`)
require it set in the calling shell.

## Generate a scenario

The shared entry point is `simulation.scenarios.generate.build_scenario`. It
emits a fresh `intersection.net.xml`, `intersection.rou.xml`, and
`intersection.sumocfg` in the output dir and returns the path to the
`.sumocfg`:

```python
from pathlib import Path

from simulation.scenarios.generate import build_scenario

cfg = build_scenario(Path("reports/simulation/scenario"))
# -> reports/simulation/scenario/intersection.sumocfg
```

The default demand profile is a 1-hour run with ~200 veh/h baseline on each
approach and a ~900 veh/h N/S rush-hour spike between sim time 1200s and 2400s.
Override any of these by passing a `demand` dict; see the docstring on
`build_scenario` for the recognised keys.

The function is idempotent: re-running with the same `out_dir` clobbers the
prior files cleanly.

## Run the baseline + predict-driven loops

The TT-68 control loop (`scripts/run_simulation.py`, Marinto stream) wraps
SUMO via TraCI and writes metrics for both controllers:

```bash
make simulate
```

Expected outputs under `reports/simulation/`:

- `scenario/` — generated net/route/cfg (gitignored)
- `baseline/metrics.csv` — fixed-time signal queue / delay / throughput per step
- `predict/metrics.csv` — predict-driven signal metrics on the same scenario
- `summary.json` — aggregate KPIs (mean delay, total throughput, max queue)
- `comparison.png` — baseline vs predict-driven plots

Both runs share the same scenario seed and demand profile, so any difference
in KPIs is attributable to the controller.

## Troubleshooting

### `FileNotFoundError: netgenerate binary not found`
`SUMO_HOME` isn't set and the binaries aren't on `PATH`. Either install the
`[simulation]` extra (which ships them inside the venv) or set `SUMO_HOME` to
an existing SUMO install.

### `traci.exceptions.FatalTraCIError: connection closed by SUMO`
Usually means SUMO crashed on startup. Re-run with `sumo` (not `sumo-gui`) and
inspect stderr; common causes are a malformed `.rou.xml` (re-run
`build_scenario`) or a port collision with a prior leaked SUMO process.

### Port collisions
TraCI defaults to port 8813. If another SUMO instance is still running
(check Task Manager / `ps aux | grep sumo`), kill it or pass an explicit
`--port` to `traci.start([...], port=N)`. The control loop in
`scripts/run_simulation.py` picks a free ephemeral port by default.

### Validating a generated scenario standalone
You can confirm a freshly built scenario is loadable by SUMO without the
control loop:

```bash
sumo -c reports/simulation/scenario/intersection.sumocfg --end 60 --no-step-log
```

A clean exit and `Performance:` block on stderr means the net/routes parsed
and SUMO simulated 60 seconds successfully.

### Headless on CI
Use `sumo` (CLI) not `sumo-gui`, and prefer `libsumo` over `traci` for ~10x
speedup since it skips the socket layer. Switch in code via
`os.environ["LIBSUMO_AS_TRACI"] = "1"` before `import traci`.
