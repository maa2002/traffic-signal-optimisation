"""End-to-end policy smoke tests for the TraCI control loop (TT-71).

Runs a real, very short (60 s) SUMO scenario under each of the two policies
that don't depend on Marinto's TT-70 branch (``fixed`` and ``naive``).
Each parametrised case verifies that:

  - ``run_baseline`` / ``run_predict_driven`` complete without raising;
  - the per-second metrics CSV is written and has the expected schema;
  - the summary dict surfaces non-negative ``mean_queue`` / ``throughput``.

Smart policies (``max-pressure`` / ``proportional``) are intentionally
*not* parametrised here — they will be wired into CI once TT-70 lands
and ``simulation.control.policies`` is importable.
"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

# Hard requirements for the simulation stack — skip the whole file if missing.
pytest.importorskip("traci")
pytest.importorskip("sumolib")

from simulation.control.baseline import run_baseline  # noqa: E402
from simulation.control.predict_driven import run_predict_driven  # noqa: E402
from simulation.scenario import build_scenario  # noqa: E402

# Two policies known to work without TT-70's policy library.
TESTABLE_POLICIES = ["fixed", "naive"]

EXPECTED_CSV_COLUMNS = {
    "t",
    "queue",
    "cumulative_arrived",
    "cumulative_departed",
    "mean_travel_time",
}


@pytest.fixture(scope="module")
def scenario(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build a fast, deterministic 60s scenario shared across the parametrisation."""
    out_dir = tmp_path_factory.mktemp("sim-tt71")
    paths = build_scenario(out_dir, seed=42, duration_s=60, rush_hour=False)
    return paths["cfg"]


@pytest.mark.parametrize("policy", TESTABLE_POLICIES)
def test_policy_runs_and_writes_csv(
    policy: str, scenario: Path, tmp_path: Path
) -> None:
    """``fixed`` and ``naive`` must both run end-to-end on a 60s scenario."""
    out_csv = tmp_path / f"{policy}_metrics.csv"

    if policy == "fixed":
        summary = run_baseline(scenario, out_csv)
    else:
        # api_url unreachable is fine — the loop falls back gracefully.
        summary = run_predict_driven(
            scenario, out_csv, api_url="http://127.0.0.1:1", policy=policy
        )

    assert out_csv.exists(), "metrics CSV must be written"

    with out_csv.open() as f:
        reader = csv.DictReader(f)
        header = set(reader.fieldnames or [])
        rows = list(reader)
    assert EXPECTED_CSV_COLUMNS.issubset(header), (
        f"CSV header missing required columns: {EXPECTED_CSV_COLUMNS - header}"
    )
    assert rows, "CSV must contain at least one row"

    assert "mean_queue" in summary
    assert "throughput" in summary
    assert summary["mean_queue"] >= 0.0
    assert summary["throughput"] >= 0.0
