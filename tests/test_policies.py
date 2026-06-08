"""Unit tests for the adaptive signal-control policy library (TT-70).

These tests are pure-Python — they instantiate each policy and call
``decide(...)`` with synthetic state dictionaries. No SUMO or TraCI
dependencies, so they always run in CI.
"""

from __future__ import annotations

import pytest

from simulation.control.policies import (
    FixedTimePolicy,
    MaxPressurePolicy,
    PolicyDecision,
    PredictiveMaxPressurePolicy,
    ProportionalPolicy,
    SignalPolicy,
    SOTLPolicy,
)
from simulation.control.policies.proportional import DEFAULT_CYCLE_LENGTH_S

# ── Fixtures / helpers ───────────────────────────────────────────────────────

_TLS = "C"  # any non-empty id; policies treat it as opaque


def _state(
    *,
    current_phase: int = 0,
    phase_elapsed_s: float = 30.0,
    predictions: dict[str, float] | None = None,
    queues: dict[str, int] | None = None,
    flows: dict[str, int] | None = None,
) -> dict[str, object]:
    return {
        "tls_id": _TLS,
        "current_phase": current_phase,
        "phase_elapsed_s": phase_elapsed_s,
        "predictions": predictions if predictions is not None else {},
        "queues": queues if queues is not None else {"N": 0, "S": 0, "E": 0, "W": 0},
        "flows": flows if flows is not None else {"N": 0, "S": 0, "E": 0, "W": 0},
    }


# ── Protocol conformance ─────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "policy",
    [
        FixedTimePolicy(),
        MaxPressurePolicy(),
        ProportionalPolicy(),
        PredictiveMaxPressurePolicy(),
        SOTLPolicy(),
    ],
)
def test_policies_satisfy_protocol(policy: object) -> None:
    assert isinstance(policy, SignalPolicy)
    assert isinstance(policy.name, str) and policy.name


# ── FixedTimePolicy ──────────────────────────────────────────────────────────


def test_fixed_time_always_keeps() -> None:
    policy = FixedTimePolicy()
    # Even with crushing off-phase load, the baseline must not move.
    decision = policy.decide(
        **_state(queues={"N": 0, "S": 0, "E": 50, "W": 50}, phase_elapsed_s=120.0)
    )
    assert decision == PolicyDecision(action="keep")


# ── MaxPressurePolicy ────────────────────────────────────────────────────────


def test_max_pressure_switches_when_off_phase_dominates() -> None:
    policy = MaxPressurePolicy(alpha=0.0, min_green_s=5.0)
    # Phase 0 is active (N-S green) but E-W has crushing queues.
    decision = policy.decide(
        **_state(
            current_phase=0,
            phase_elapsed_s=30.0,
            queues={"N": 0, "S": 0, "E": 20, "W": 20},
        )
    )
    assert decision.action == "switch"
    assert decision.target_phase == 1
    assert decision.extend_seconds > 0


def test_max_pressure_keeps_under_min_green() -> None:
    policy = MaxPressurePolicy(alpha=0.0, min_green_s=10.0)
    # Off-phase dominates but min-green not yet reached.
    decision = policy.decide(
        **_state(
            current_phase=0,
            phase_elapsed_s=3.0,
            queues={"N": 0, "S": 0, "E": 20, "W": 20},
        )
    )
    assert decision == PolicyDecision(action="keep")


def test_max_pressure_keeps_when_current_phase_dominates() -> None:
    policy = MaxPressurePolicy(alpha=0.0, min_green_s=5.0)
    decision = policy.decide(
        **_state(
            current_phase=0,
            phase_elapsed_s=30.0,
            queues={"N": 20, "S": 20, "E": 1, "W": 1},
        )
    )
    assert decision.action == "keep"


def test_max_pressure_deadband_prevents_thrash() -> None:
    """Near-symmetric pressure → no switch (deadband)."""
    policy = MaxPressurePolicy(alpha=0.0, min_green_s=5.0)
    decision = policy.decide(
        **_state(
            current_phase=0,
            phase_elapsed_s=30.0,
            queues={"N": 5, "S": 5, "E": 5, "W": 5},  # identical pressure
        )
    )
    assert decision.action == "keep"


def test_max_pressure_uses_predictions_when_alpha_one() -> None:
    """With alpha=1 the policy ignores current queues and follows the forecast."""
    policy = MaxPressurePolicy(alpha=1.0, min_green_s=5.0)
    decision = policy.decide(
        **_state(
            current_phase=0,
            phase_elapsed_s=30.0,
            queues={"N": 50, "S": 50, "E": 0, "W": 0},  # queues say keep
            predictions={"N": 0.0, "S": 0.0, "E": 200.0, "W": 200.0},  # forecast says switch
        )
    )
    assert decision.action == "switch"
    assert decision.target_phase == 1


# ── ProportionalPolicy ───────────────────────────────────────────────────────


def test_proportional_extends_to_max_under_heavy_asymmetric_load() -> None:
    """Active phase carries ~all predicted demand → green clamped to max_green_s."""
    policy = ProportionalPolicy(cycle_length_s=60.0, min_green_s=8.0, max_green_s=40.0)
    decision = policy.decide(
        **_state(
            current_phase=0,
            phase_elapsed_s=0.0,
            predictions={"N": 500.0, "S": 500.0, "E": 1.0, "W": 1.0},
        )
    )
    assert decision.action == "extend"
    # Raw split would be ~59.9s; clamped to max_green_s=40.
    assert decision.extend_seconds == pytest.approx(40.0)


def test_proportional_falls_back_to_even_cycle_when_predictions_empty() -> None:
    policy = ProportionalPolicy(cycle_length_s=60.0, min_green_s=8.0, max_green_s=40.0)
    decision = policy.decide(
        **_state(current_phase=0, phase_elapsed_s=0.0, predictions={}),
    )
    assert decision.action == "extend"
    # Even split of 60s across 2 phases = 30s each, within clamp.
    assert decision.extend_seconds == pytest.approx(30.0)


def test_proportional_falls_back_when_all_predictions_zero() -> None:
    policy = ProportionalPolicy(cycle_length_s=60.0, min_green_s=8.0, max_green_s=40.0)
    decision = policy.decide(
        **_state(
            current_phase=1,
            phase_elapsed_s=0.0,
            predictions={"N": 0.0, "S": 0.0, "E": 0.0, "W": 0.0},
        )
    )
    assert decision.action == "extend"
    assert decision.extend_seconds == pytest.approx(30.0)


def test_proportional_switches_after_target_green_elapsed() -> None:
    policy = ProportionalPolicy(cycle_length_s=60.0, min_green_s=8.0, max_green_s=40.0)
    decision = policy.decide(
        **_state(
            current_phase=0,
            phase_elapsed_s=45.0,  # exceeds the 40s max for an extension-favoured phase
            predictions={"N": 500.0, "S": 500.0, "E": 10.0, "W": 10.0},
        )
    )
    assert decision.action == "switch"
    assert decision.target_phase == 1


def test_proportional_default_cycle_length_constant() -> None:
    """Sanity check that the module-level constant matches the documented default."""
    assert DEFAULT_CYCLE_LENGTH_S == 60.0


# ── PredictiveMaxPressurePolicy ──────────────────────────────────────────────


def test_predictive_max_pressure_switches_under_heavy_asymmetric_load() -> None:
    """Off-phase has both queue and predicted-demand load → switch."""
    policy = PredictiveMaxPressurePolicy(alpha=0.5, min_green_s=5.0)
    decision = policy.decide(
        **_state(
            current_phase=0,
            phase_elapsed_s=30.0,
            queues={"N": 0, "S": 0, "E": 25, "W": 25},
            predictions={"N": 0.0, "S": 0.0, "E": 150.0, "W": 150.0},
        )
    )
    assert decision.action == "switch"
    assert decision.target_phase == 1
    assert decision.extend_seconds > 0


def test_predictive_max_pressure_respects_min_green() -> None:
    """No switch is allowed while phase_elapsed_s < min_green_s."""
    policy = PredictiveMaxPressurePolicy(alpha=0.5, min_green_s=10.0)
    decision = policy.decide(
        **_state(
            current_phase=0,
            phase_elapsed_s=3.0,
            queues={"N": 0, "S": 0, "E": 30, "W": 30},
            predictions={"N": 0.0, "S": 0.0, "E": 200.0, "W": 200.0},
        )
    )
    assert decision == PolicyDecision(action="keep")


def test_predictive_max_pressure_graceful_when_predictions_empty() -> None:
    """Falls back to pure-queue MaxPressure behaviour when predictions are absent."""
    policy = PredictiveMaxPressurePolicy(alpha=0.4, min_green_s=5.0)
    decision = policy.decide(
        **_state(
            current_phase=0,
            phase_elapsed_s=30.0,
            queues={"N": 0, "S": 0, "E": 25, "W": 25},
            predictions={},
        )
    )
    assert decision.action == "switch"
    assert decision.target_phase == 1


def test_predictive_max_pressure_alpha_zero_follows_prediction_only() -> None:
    """With alpha=0 the policy ignores current queues entirely."""
    policy = PredictiveMaxPressurePolicy(alpha=0.0, min_green_s=5.0)
    decision = policy.decide(
        **_state(
            current_phase=0,
            phase_elapsed_s=30.0,
            queues={"N": 50, "S": 50, "E": 0, "W": 0},  # queues say keep
            predictions={"N": 0.0, "S": 0.0, "E": 200.0, "W": 200.0},  # forecast says switch
        )
    )
    assert decision.action == "switch"
    assert decision.target_phase == 1


def test_predictive_max_pressure_alpha_one_matches_pure_max_pressure() -> None:
    """With alpha=1 the predictive policy behaves like vanilla MaxPressure (alpha=0)."""
    pmp = PredictiveMaxPressurePolicy(alpha=1.0, min_green_s=5.0)
    mp = MaxPressurePolicy(alpha=0.0, min_green_s=5.0)
    # Predictions point the *other* way; with alpha=1 PMP must ignore them.
    state_kwargs = _state(
        current_phase=0,
        phase_elapsed_s=30.0,
        queues={"N": 20, "S": 20, "E": 1, "W": 1},
        predictions={"N": 0.0, "S": 0.0, "E": 500.0, "W": 500.0},
    )
    assert pmp.decide(**state_kwargs).action == mp.decide(**state_kwargs).action


def test_predictive_max_pressure_prediction_floor_filters_noise() -> None:
    """Predictions below the floor must not trigger a switch on their own."""
    policy = PredictiveMaxPressurePolicy(
        alpha=0.0, min_green_s=5.0, prediction_floor=10.0
    )
    decision = policy.decide(
        **_state(
            current_phase=0,
            phase_elapsed_s=30.0,
            queues={"N": 0, "S": 0, "E": 0, "W": 0},
            # Off-phase predictions are *above* the on-phase ones, but all below the floor.
            predictions={"N": 1.0, "S": 1.0, "E": 4.0, "W": 4.0},
        )
    )
    assert decision.action == "keep"


# ── SOTLPolicy ───────────────────────────────────────────────────────────────


def test_sotl_switches_under_heavy_asymmetric_load() -> None:
    """A single tick with off-phase load above theta → switch."""
    policy = SOTLPolicy(theta=30.0, min_green_s=5.0, switch_seconds=10.0)
    decision = policy.decide(
        **_state(
            current_phase=0,
            phase_elapsed_s=30.0,
            queues={"N": 0, "S": 0, "E": 40, "W": 40},  # off-phase sum = 80 > theta
        )
    )
    assert decision.action == "switch"
    assert decision.target_phase == 1
    assert decision.extend_seconds == pytest.approx(10.0)


def test_sotl_respects_min_green() -> None:
    """No switch may fire while phase_elapsed_s <= min_green_s, even past theta."""
    policy = SOTLPolicy(theta=30.0, min_green_s=10.0)
    decision = policy.decide(
        **_state(
            current_phase=0,
            phase_elapsed_s=3.0,
            queues={"N": 0, "S": 0, "E": 40, "W": 40},  # accumulator well past theta
        )
    )
    assert decision == PolicyDecision(action="keep")
    # Counter still accumulates so a subsequent above-min-green tick will fire.
    assert policy.counter == pytest.approx(80.0)


def test_sotl_graceful_when_predictions_empty() -> None:
    """SOTL ignores predictions entirely — empty dict must not raise."""
    policy = SOTLPolicy(theta=60.0, min_green_s=5.0)
    decision = policy.decide(
        **_state(
            current_phase=0,
            phase_elapsed_s=20.0,
            predictions={},
            queues={"N": 0, "S": 0, "E": 5, "W": 5},
        )
    )
    assert decision.action == "keep"


def test_sotl_counter_resets_on_switch() -> None:
    """After a switch fires the counter must zero out for the next phase."""
    policy = SOTLPolicy(theta=10.0, min_green_s=5.0)
    # Accumulate until a switch fires.
    decision = policy.decide(
        **_state(
            current_phase=0,
            phase_elapsed_s=30.0,
            queues={"N": 0, "S": 0, "E": 20, "W": 20},
        )
    )
    assert decision.action == "switch"
    assert policy.counter == pytest.approx(0.0)


# ── PolicyDecision validation ────────────────────────────────────────────────


def test_policy_decision_switch_requires_target_phase() -> None:
    with pytest.raises(ValueError, match="target_phase"):
        PolicyDecision(action="switch")


def test_policy_decision_rejects_negative_extend() -> None:
    with pytest.raises(ValueError, match="extend_seconds"):
        PolicyDecision(action="extend", extend_seconds=-1.0)
