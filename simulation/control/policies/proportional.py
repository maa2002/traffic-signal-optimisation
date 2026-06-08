"""Prediction-driven proportional-split signal controller (TT-70).

Concept
-------
At each decision tick, allocate the cycle's green budget to each phase
in proportion to that phase's share of predicted demand:

    green(p) = clamp(min, max,  pred_demand(p) / total_pred * cycle_length)

If predictions are missing, empty, or sum to zero, fall back to an even
split of the cycle. The policy enforces ``min_green`` before switching
so that the SUMO program is never starved.

SUMO program mapping
--------------------
Same 2-phase mapping as :class:`MaxPressurePolicy` — phase 0 serves
N+S, phase 1 serves E+W. Lefts are folded into the through movement.
"""

from __future__ import annotations

from typing import Final

from simulation.control.policies.base import PolicyDecision

DEFAULT_CYCLE_LENGTH_S: Final[float] = 60.0
DEFAULT_MIN_GREEN_S: Final[float] = 8.0
DEFAULT_MAX_GREEN_S: Final[float] = 40.0

_PHASE_APPROACHES: Final[dict[int, tuple[str, ...]]] = {
    0: ("N", "S"),
    1: ("E", "W"),
}


class ProportionalPolicy:
    """Allocate green time per phase in proportion to predicted demand.

    Parameters
    ----------
    cycle_length_s:
        Total cycle length distributed across phases. Defaults to 60 s.
    min_green_s:
        Per-phase floor. Must be > 0 and small enough that
        ``2 * min_green_s <= cycle_length_s``.
    max_green_s:
        Per-phase ceiling. Caps the allocation under extreme asymmetry.
    """

    name = "proportional"

    def __init__(
        self,
        *,
        cycle_length_s: float = DEFAULT_CYCLE_LENGTH_S,
        min_green_s: float = DEFAULT_MIN_GREEN_S,
        max_green_s: float = DEFAULT_MAX_GREEN_S,
    ) -> None:
        if cycle_length_s <= 0:
            raise ValueError(f"cycle_length_s must be > 0; got {cycle_length_s}")
        if min_green_s <= 0:
            raise ValueError(f"min_green_s must be > 0; got {min_green_s}")
        if max_green_s < min_green_s:
            raise ValueError(
                f"max_green_s ({max_green_s}) must be >= min_green_s ({min_green_s})"
            )
        n_phases = len(_PHASE_APPROACHES)
        if n_phases * min_green_s > cycle_length_s:
            raise ValueError(
                f"cycle_length_s ({cycle_length_s}) too short for "
                f"{n_phases} phases at min_green_s={min_green_s}"
            )
        self.cycle_length_s = cycle_length_s
        self.min_green_s = min_green_s
        self.max_green_s = max_green_s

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
        del tls_id, queues, flows  # unused — kept to satisfy SignalPolicy protocol

        splits = self._compute_splits(predictions)
        target_green = splits.get(current_phase, self.min_green_s)

        # Enforce min-green before any switch.
        if phase_elapsed_s < self.min_green_s:
            remaining = max(0.0, target_green - phase_elapsed_s)
            return PolicyDecision(action="extend", extend_seconds=remaining)

        # If current phase still has its allocation left, extend.
        if phase_elapsed_s < target_green:
            return PolicyDecision(
                action="extend",
                extend_seconds=target_green - phase_elapsed_s,
            )

        # Otherwise hand off to the next phase.
        next_phase = (current_phase + 1) % len(_PHASE_APPROACHES)
        return PolicyDecision(
            action="switch",
            target_phase=next_phase,
            extend_seconds=splits.get(next_phase, self.min_green_s),
        )

    # ── Internals ────────────────────────────────────────────────────────────

    def _compute_splits(self, predictions: dict[str, float]) -> dict[int, float]:
        """Per-phase green allocation, summing to ``cycle_length_s``.

        Falls back to an even split when predictions are missing or
        non-positive.
        """
        n_phases = len(_PHASE_APPROACHES)
        even_share = self.cycle_length_s / n_phases

        if not predictions:
            return {p: self._clamp(even_share) for p in _PHASE_APPROACHES}

        demand: dict[int, float] = {
            p: max(0.0, sum(predictions.get(a, 0.0) for a in served))
            for p, served in _PHASE_APPROACHES.items()
        }
        total = sum(demand.values())
        if total <= 0.0:
            return {p: self._clamp(even_share) for p in _PHASE_APPROACHES}

        raw = {p: demand[p] / total * self.cycle_length_s for p in _PHASE_APPROACHES}
        return {p: self._clamp(raw[p]) for p in _PHASE_APPROACHES}

    def _clamp(self, green_s: float) -> float:
        return max(self.min_green_s, min(self.max_green_s, green_s))
