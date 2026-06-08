"""Smoke tests for the SUMO signal-control simulation modules (TT-69).

These tests only verify that the interfaces shipped by the ML / infra streams
are importable and have the agreed shapes. The actual SUMO run is intentionally
skipped because it is slow and requires a functioning libsumo/traci install —
``pytest.importorskip`` causes the whole module to skip when SUMO is absent.
"""

from __future__ import annotations

import inspect

import pytest

# Hard requirements for the simulation stack — skip the whole file if missing.
pytest.importorskip("traci")
pytest.importorskip("sumolib")


def test_generate_scenario_signature() -> None:
    """``simulation.scenarios.generate.build_scenario`` must exist with the agreed signature."""
    module = pytest.importorskip("simulation.scenarios.generate")
    assert hasattr(module, "build_scenario"), "build_scenario must be exported"
    sig = inspect.signature(module.build_scenario)
    params = list(sig.parameters)
    assert params[:2] == ["out_dir", "demand"], (
        f"build_scenario should accept (out_dir, demand=None); got {params}"
    )


def test_baseline_controller_signature() -> None:
    """``simulation.control.baseline.run_baseline`` must exist."""
    module = pytest.importorskip("simulation.control.baseline")
    assert hasattr(module, "run_baseline"), "run_baseline must be exported"
    assert callable(module.run_baseline)


def test_predict_driven_controller_signature() -> None:
    """``simulation.control.predict_driven.run_predict_driven`` must exist."""
    module = pytest.importorskip("simulation.control.predict_driven")
    assert hasattr(module, "run_predict_driven"), "run_predict_driven must be exported"
    assert callable(module.run_predict_driven)


def test_compare_signature() -> None:
    """``simulation.control.compare`` must expose the agreed (sumocfg, api_url, duration_s) API."""
    module = pytest.importorskip("simulation.control.compare")
    compare_fn = getattr(module, "compare", None)
    assert callable(compare_fn), "compare must be a callable"
    sig = inspect.signature(compare_fn)
    params = list(sig.parameters)
    expected = ["sumocfg", "api_url", "duration_s"]
    assert params[: len(expected)] == expected, (
        f"compare should accept (sumocfg, api_url, duration_s, ...); got {params}"
    )


@pytest.mark.slow
@pytest.mark.skip(reason="SUMO end-to-end run is slow; smoke test only validates interfaces")
def test_compare_end_to_end_placeholder() -> None:
    """Placeholder for the real SUMO end-to-end comparison run.

    Intentionally skip-marked: we keep the test in the suite so engineers see
    where to flip the switch once a fast headless scenario is wired up, but we
    do not pay the SUMO startup cost on every CI run.
    """
    pytest.skip("Slow SUMO run intentionally skipped — see comment.")
