"""MaxPressure adaptive signal controller (TT-70).

Reference
---------
Varaiya, P. (2013). *Max pressure control of a network of signalized
intersections*. Transportation Research Part C, 36, 177–195.

Concept
-------
For each candidate phase :math:`p`, pressure is

    pressure(p) = sum over served lanes l of  (queue_in(l) - queue_out(l))

The controller picks the phase with maximum pressure. Provably
stabilising when feasible. We add a forward-looking blend with the ML
prediction so that the controller can pre-empt building queues before
they materialise at the stop line:

    score(p) = (1 - alpha) * queue_pressure(p) + alpha * predicted_pressure(p)

with ``alpha=0`` recovering classic MaxPressure and ``alpha=1`` being a
pure prediction-driven scheduler.

SUMO program mapping
--------------------
The conceptual 4-phase intersection (N-S through, N-S left, E-W
through, E-W left) is collapsed to the simpler 2-phase program our
scenario ships — phase 0 = N-S green, phase 1 = E-W green. Pressure
for the N-S phase aggregates ``queues["N"] + queues["S"]`` against the
crossing flow ``queues["E"] + queues["W"]`` (and vice versa). Lefts
are folded into the through movement because the scenario has no
dedicated turn pockets. When a future scenario adds 4 phases the
policy can be extended by enriching the ``_PHASE_APPROACHES`` map; the
public API does not change.

Constants are exposed at module level for tuning from experiments /
config.
"""

from __future__ import annotations

from typing import Final

from simulation.control.policies.base import PolicyDecision

# ── Tunables ─────────────────────────────────────────────────────────────────

DEFAULT_ALPHA: Final[float] = 0.0
"""Blend weight on the PREDICTION term (0 = pure queue, 1 = pure prediction).

Default is the textbook pure-queue Varaiya form. The prediction blend is
left in the implementation for ablation / experimentation, but defaulting
to 0 keeps the policy's two terms commensurable: queue is in units of
vehicles halting at the stop line, while predictions are in units of
vehicles per 5-minute flow forecast — at alpha=0.5 the prediction term's
larger raw magnitude overwhelms the queue signal and the controller will
starve the heavier approach. The hybrid behaviour lives in
:class:`PredictiveMaxPressurePolicy` instead, where the score is
normalised to comparable scales by construction.

Note: ``PredictiveMaxPressurePolicy.alpha`` uses the OPPOSITE convention
(weight on the queue term). Don't sweep ``alpha`` across both classes
expecting the same semantics — they're inverses by design. If you need
parity, set ``MaxPressurePolicy(alpha=a)`` against
``PredictiveMaxPressurePolicy(alpha=1-a)``."""

DEFAULT_MIN_GREEN_S: Final[float] = 15.0
"""Minimum seconds a phase must remain active before MaxPressure may switch.

Aligned with the SUMO scenario's 30 s programmed green so the controller
can't slice a productive green in half. Lower values caused starvation."""

DEFAULT_SWITCH_SECONDS: Final[float] = 8.0
"""Green duration granted to the new phase on a switch (unused on the live
switch path; SUMO advances through yellow at the programmed duration)."""

PRESSURE_DEADBAND: Final[float] = 3.0
"""Switch only when the off-phase pressure beats the on-phase by this margin.

Higher than 1.0 to avoid thrashing under near-symmetric load."""

# Map from logical phase index → tuple of (served_approaches, crossing_approaches).
# Phase 0 (N-S green) serves the N+S movements; the crossing (yielding) movements
# are E+W. Phase 1 is the mirror.
_PHASE_APPROACHES: Final[dict[int, tuple[tuple[str, ...], tuple[str, ...]]]] = {
    0: (("N", "S"), ("E", "W")),
    1: (("E", "W"), ("N", "S")),
}


class MaxPressurePolicy:
    """MaxPressure controller mapped to a 2-phase SUMO program.

    Parameters
    ----------
    alpha:
        Blend weight on the predicted-flow term in ``[0, 1]``. ``0.5``
        gives equal weight to current queues and forecast demand.
    min_green_s:
        Lower bound on phase dwell time. Hard-enforced before any switch.
    switch_seconds:
        Green time granted to the freshly-selected phase on a switch.
    """

    name = "max-pressure"

    def __init__(
        self,
        *,
        alpha: float = DEFAULT_ALPHA,
        min_green_s: float = DEFAULT_MIN_GREEN_S,
        switch_seconds: float = DEFAULT_SWITCH_SECONDS,
    ) -> None:
        if not 0.0 <= alpha <= 1.0:
            raise ValueError(f"alpha must be in [0, 1]; got {alpha}")
        if min_green_s < 0:
            raise ValueError(f"min_green_s must be >= 0; got {min_green_s}")
        if switch_seconds < 0:
            raise ValueError(f"switch_seconds must be >= 0; got {switch_seconds}")
        self.alpha = alpha
        self.min_green_s = min_green_s
        self.switch_seconds = switch_seconds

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

        pressures = {
            phase: self._pressure(phase, predictions=predictions, queues=queues)
            for phase in _PHASE_APPROACHES
        }
        best_phase = max(pressures, key=lambda p: pressures[p])

        # Hold current phase if min-green not yet satisfied.
        if phase_elapsed_s < self.min_green_s:
            return PolicyDecision(action="keep")

        # SUMO programs may report intermediate yellow/clearance phase indices
        # outside our logical green-phase map. Hold until SUMO returns to one
        # of the green phases we control.
        if current_phase not in _PHASE_APPROACHES:
            return PolicyDecision(action="keep")

        # Hold if the current phase already has the (deadbanded) best pressure.
        if best_phase == current_phase:
            return PolicyDecision(action="keep")

        if pressures[best_phase] - pressures[current_phase] < PRESSURE_DEADBAND:
            return PolicyDecision(action="keep")

        return PolicyDecision(
            action="switch",
            target_phase=best_phase,
            extend_seconds=self.switch_seconds,
        )

    # ── Internals ────────────────────────────────────────────────────────────

    def _pressure(
        self,
        phase: int,
        *,
        predictions: dict[str, float],
        queues: dict[str, int],
    ) -> float:
        served, crossing = _PHASE_APPROACHES[phase]
        queue_pressure = sum(queues.get(a, 0) for a in served) - sum(
            queues.get(a, 0) for a in crossing
        )
        if not predictions:
            return float(queue_pressure)
        pred_pressure = sum(predictions.get(a, 0.0) for a in served) - sum(
            predictions.get(a, 0.0) for a in crossing
        )
        return (1.0 - self.alpha) * float(queue_pressure) + self.alpha * float(pred_pressure)
