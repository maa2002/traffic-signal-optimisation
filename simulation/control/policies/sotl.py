"""Self-Organizing Traffic Lights (SOTL) adaptive controller (TT-74).

Reference
---------
Gershenson, C. (2005). *Self-organizing traffic lights*. Complex Systems,
16(1), 29-53.

Concept
-------
A parameter-light threshold controller: at every decision tick we
accumulate "pressure" as a running counter of halting vehicles waiting
on the *off-phase* approaches. When that counter exceeds ``theta`` and
the current phase has had at least ``min_green_s`` of green, the
controller switches and resets the counter.

Pseudocode::

    counter += sum(queues on off-phase approaches)
    if counter > theta and phase_elapsed_s >= min_green_s:
        switch
        counter = 0

This is robust, has only two knobs, and is straightforward to explain
in a demo — making it a useful baseline alongside Predictive
MaxPressure.

State
-----
The SOTL counter is *stateful across decisions*. Each `decide()` call
increments it and (potentially) resets it on a switch. The harness
must therefore reuse the same policy instance across the run; do not
re-instantiate per tick.

SUMO program mapping
--------------------
Same 2-phase mapping as the other policies — phase 0 serves N+S, phase
1 serves E+W.
"""

from __future__ import annotations

from typing import Final

from simulation.control.policies.base import PolicyDecision

# ── Tunables ─────────────────────────────────────────────────────────────────

DEFAULT_THETA: Final[float] = 60.0
"""Switch threshold (accumulated queue-vehicles on the off-phase approaches)."""

DEFAULT_MIN_GREEN_S: Final[float] = 8.0
"""Lower bound on phase dwell time before a switch may fire."""

DEFAULT_SWITCH_SECONDS: Final[float] = 10.0
"""Green duration granted to the new phase on a switch."""

# Phase 0 serves N+S; the off-phase (the approaches whose queues "build up
# pressure" while we sit in phase 0) is therefore E+W. Phase 1 is the mirror.
_OFF_PHASE_APPROACHES: Final[dict[int, tuple[str, ...]]] = {
    0: ("E", "W"),
    1: ("N", "S"),
}


class SOTLPolicy:
    """Self-Organizing Traffic Lights — threshold-based adaptive controller.

    Algorithm (per decide call)::

        counter[phase] += sum(halting_vehicles_on_off_phase_approaches)
        if counter[current_phase] > theta and phase_elapsed_s > min_green_s:
            switch
            counter = 0

    Parameters
    ----------
    theta:
        Switch threshold (accumulated off-phase queue vehicles).
        Default ``60``.
    min_green_s:
        Lower bound on green. Default ``8.0``.
    switch_seconds:
        Duration granted to the new phase on a switch. Default ``10.0``.
    """

    name = "sotl"

    def __init__(
        self,
        *,
        theta: float = DEFAULT_THETA,
        min_green_s: float = DEFAULT_MIN_GREEN_S,
        switch_seconds: float = DEFAULT_SWITCH_SECONDS,
    ) -> None:
        if theta <= 0:
            raise ValueError(f"theta must be > 0; got {theta}")
        if min_green_s < 0:
            raise ValueError(f"min_green_s must be >= 0; got {min_green_s}")
        if switch_seconds < 0:
            raise ValueError(f"switch_seconds must be >= 0; got {switch_seconds}")
        self.theta = float(theta)
        self.min_green_s = float(min_green_s)
        self.switch_seconds = float(switch_seconds)
        self._counter: float = 0.0

    # ── Public API ───────────────────────────────────────────────────────────

    @property
    def counter(self) -> float:
        """Current pressure accumulator (exposed for tests / introspection)."""
        return self._counter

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
        del tls_id, predictions, flows  # SOTL is queue-only

        # SUMO programs may report intermediate yellow/clearance phases not in our
        # logical map. Hold without accumulating until SUMO returns to a green
        # phase we recognise.
        if current_phase not in _OFF_PHASE_APPROACHES:
            return PolicyDecision(action="keep")

        off_phase_approaches = _OFF_PHASE_APPROACHES[current_phase]
        off_phase_queue = sum(queues.get(a, 0) for a in off_phase_approaches)
        self._counter += float(off_phase_queue)

        if self._counter > self.theta and phase_elapsed_s > self.min_green_s:
            next_phase = 1 - current_phase  # 2-phase toggle
            self._counter = 0.0
            return PolicyDecision(
                action="switch",
                target_phase=next_phase,
                extend_seconds=self.switch_seconds,
            )

        return PolicyDecision(action="keep")
