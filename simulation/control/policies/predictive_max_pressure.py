"""Predictive MaxPressure adaptive signal controller (TT-74).

Reference
---------
Extends Varaiya, P. (2013), *Max pressure control of a network of
signalized intersections*, Transportation Research Part C, 36, 177-195,
with a rolling prediction horizon.

Concept
-------
Classic MaxPressure computes pressure from *instantaneous* queues only,
which means the controller only reacts to a surge after vehicles have
already accumulated at the stop line. With a 15-min upstream forecast
available we can do better: blend the current queue with the predicted
demand so the controller anticipates the next surge.

For each candidate phase ``p``:

    score(p) = sum over served approaches of
                 (alpha * queue_now + (1 - alpha) * predicted_demand)
             - sum over crossing (downstream) approaches of the same.

``alpha = 1.0`` recovers pure-instantaneous MaxPressure (parity with
:class:`MaxPressurePolicy(alpha=0.0)`).  ``alpha = 0.0`` is a pure
prediction scheduler. Default ``alpha = 0.4`` weights the future
slightly heavier than the present, biased to pre-emption.

Predictions below ``prediction_floor`` veh/5-min are zeroed out — this
filters noise on quiet approaches that would otherwise destabilise the
pressure computation when current queues are also near zero.

SUMO program mapping
--------------------
Identical to :class:`simulation.control.policies.max_pressure.MaxPressurePolicy`
— phase 0 serves N+S, phase 1 serves E+W. Lefts folded into through.
The phase map is imported from that module so it stays a single source
of truth.
"""

from __future__ import annotations

from typing import Final

from simulation.control.policies.base import PolicyDecision
from simulation.control.policies.max_pressure import _PHASE_APPROACHES

# ── Tunables ─────────────────────────────────────────────────────────────────

DEFAULT_ALPHA: Final[float] = 0.7
"""Blend weight on the *current queue* term (1 = pure queue, 0 = pure prediction).

Queue-dominant by default: real cars at the stop line beat any forecast in
terms of demo-stability. Prediction acts as a tiebreaker / pre-emption nudge.

Note: this is the opposite convention from :class:`MaxPressurePolicy.alpha`,
which weights the *prediction*. The TT-74 spec defines ``alpha`` as the
queue-side weight; we stay faithful to that.
"""

DEFAULT_MIN_GREEN_S: Final[float] = 15.0
"""Minimum seconds a phase must remain active before a switch is allowed.

Aligned with the SUMO scenario's 30 s programmed green so the controller
can't slice a productive green in half. Lower values caused starvation:
the policy switched away from heavily queued approaches before they had
time to clear, accumulating *more* queue than fixed-time."""

DEFAULT_SWITCH_SECONDS: Final[float] = 8.0
"""Green duration granted to the new phase on a switch.

Currently unused on the switch path (SUMO advances through yellow and the
next green at its programmed duration); retained for API parity with the
other policies and for future use if `extend` actions are added."""

DEFAULT_PREDICTION_FLOOR: Final[float] = 5.0
"""Per-approach prediction noise floor in veh/5-min. Lower values are clamped to 0."""

DEFAULT_DEADBAND: Final[float] = 4.0
"""Minimum pressure margin (cars) required to switch away from the current phase.

Higher than `MaxPressurePolicy.PRESSURE_DEADBAND` because the predictive
score has higher variance (forecasts wobble) — a wider deadband stops the
controller thrashing under noisy predictions."""

PREDICTION_WINDOW_S: Final[float] = 300.0
"""Forecast horizon of the upstream predictor — 5 minutes in seconds."""

PREDICTION_HORIZON_S: Final[float] = 30.0
"""Time window over which we expect predicted arrivals to materialise.

Used to convert ``veh / 5-min`` predictions into ``expected arrivals during
the next green`` so the prediction term shares units with the queue term.
Matched to the SUMO scenario's 30 s programmed green — a 150 veh/5-min
forecast then maps to ~15 cars in expected arrivals, directly comparable
to a queue of 0-30 cars."""


class PredictiveMaxPressurePolicy:
    """MaxPressure controller that anticipates demand via a prediction horizon.

    For each candidate phase, computes pressure as::

        pressure[phase] = sum( alpha * queue_now + (1 - alpha) * predicted_demand
                                for approach in phase )
                        - sum( same for downstream approaches )

    where ``predicted_demand`` is the per-approach 15-min-ahead forecast
    from the upstream prediction service. This lets the controller switch
    *before* a surge actually queues up, unlike pure-instantaneous
    MaxPressure.

    Parameters
    ----------
    alpha:
        Blend between current queue (``1.0``) and prediction (``0.0``).
        Default ``0.4`` (slightly future-weighted).
    min_green_s:
        Lower bound on green time per phase. Default ``6.0``.
    switch_seconds:
        Phase duration to set on a switch decision. Default ``8.0``.
    prediction_floor:
        Predictions below this veh/5-min are treated as ``0`` (filters
        out noise on quiet approaches). Default ``5.0``.
    """

    name = "predictive-max-pressure"

    def __init__(
        self,
        *,
        alpha: float = DEFAULT_ALPHA,
        min_green_s: float = DEFAULT_MIN_GREEN_S,
        switch_seconds: float = DEFAULT_SWITCH_SECONDS,
        prediction_floor: float = DEFAULT_PREDICTION_FLOOR,
        deadband: float = DEFAULT_DEADBAND,
    ) -> None:
        if not 0.0 <= alpha <= 1.0:
            raise ValueError(f"alpha must be in [0, 1]; got {alpha}")
        if min_green_s < 0:
            raise ValueError(f"min_green_s must be >= 0; got {min_green_s}")
        if switch_seconds < 0:
            raise ValueError(f"switch_seconds must be >= 0; got {switch_seconds}")
        if prediction_floor < 0:
            raise ValueError(f"prediction_floor must be >= 0; got {prediction_floor}")
        if deadband < 0:
            raise ValueError(f"deadband must be >= 0; got {deadband}")
        self.alpha = alpha
        self.min_green_s = min_green_s
        self.switch_seconds = switch_seconds
        self.prediction_floor = prediction_floor
        self.deadband = deadband

    # ── Public API ───────────────────────────────────────────────────────────

    def decide(
        self,
        *,
        tls_id: str,
        current_phase: int,
        phase_elapsed_s: float,
        predictions: dict[str, float],
        queues: dict[str, int],
        flows: dict[str, int],
    ) -> PolicyDecision:
        del tls_id, flows  # unused — kept to satisfy SignalPolicy protocol

        filtered_predictions = self._filter_predictions(predictions)

        pressures = {
            phase: self._pressure(
                phase, predictions=filtered_predictions, queues=queues
            )
            for phase in _PHASE_APPROACHES
        }
        best_phase = max(pressures, key=lambda p: pressures[p])

        if phase_elapsed_s < self.min_green_s:
            return PolicyDecision(action="keep")

        # SUMO programs may report intermediate yellow/clearance phases not in our
        # logical green-phase map. Treat any unknown phase as "not yet a green
        # phase we control" and just hold until SUMO returns to one of 0/1.
        if current_phase not in _PHASE_APPROACHES:
            return PolicyDecision(action="keep")

        if best_phase == current_phase:
            return PolicyDecision(action="keep")

        if pressures[best_phase] - pressures[current_phase] < self.deadband:
            return PolicyDecision(action="keep")

        return PolicyDecision(
            action="switch",
            target_phase=best_phase,
            extend_seconds=self.switch_seconds,
        )

    # ── Internals ────────────────────────────────────────────────────────────

    def _filter_predictions(self, predictions: dict[str, float]) -> dict[str, float]:
        """Zero out predictions below the noise floor."""
        if not predictions:
            return {}
        return {
            a: (v if v >= self.prediction_floor else 0.0)
            for a, v in predictions.items()
        }

    def _pressure(
        self,
        phase: int,
        *,
        predictions: dict[str, float],
        queues: dict[str, int],
    ) -> float:
        served, crossing = _PHASE_APPROACHES[phase]
        queue_served = sum(queues.get(a, 0) for a in served)
        queue_crossing = sum(queues.get(a, 0) for a in crossing)
        queue_pressure = float(queue_served - queue_crossing)
        if not predictions:
            return queue_pressure
        # Scale predictions from veh/5-min into "expected arrivals during the
        # next green window" so prediction and queue share units (cars).
        # Without this, raw veh/5-min values (~50-200) overwhelm queue values
        # (~0-30) at any alpha < 1, starving heavily queued approaches.
        # PREDICTION_HORIZON_S (30 s) matches the SUMO programmed green so a
        # 150 veh/5-min forecast → ~15 expected arrivals, comparable to a
        # queue of 0-30 cars.
        scale = PREDICTION_HORIZON_S / PREDICTION_WINDOW_S
        pred_served = sum(predictions.get(a, 0.0) for a in served) * scale
        pred_crossing = sum(predictions.get(a, 0.0) for a in crossing) * scale
        pred_pressure = float(pred_served - pred_crossing)
        return self.alpha * queue_pressure + (1.0 - self.alpha) * pred_pressure
