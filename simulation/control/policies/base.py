"""Shared contract for adaptive signal-control policies (TT-70).

The TraCI loop samples per-approach state at every decision tick and
calls :meth:`SignalPolicy.decide`. The policy returns a
:class:`PolicyDecision` describing whether the loop should keep the
current phase, extend it, or switch to a target phase. Policies are
pure-Python and SUMO/TraCI-free so they can be unit-tested in CI
without the simulator.

Approach convention
-------------------
Approach keys are the cardinal directions ``"N"``, ``"S"``, ``"E"``,
``"W"``. The SUMO scenario uses a 2-phase program where phase 0 serves
N-S and phase 1 serves E-W; policies map their internal phase choice
to that program (see :mod:`simulation.control.policies.max_pressure`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable

Approach = Literal["N", "S", "E", "W"]
"""Compass approach label used as a key in predictions/queues/flows dicts."""


@dataclass
class PolicyDecision:
    """What the policy wants the TraCI loop to do at this decision tick.

    Attributes
    ----------
    action:
        ``"keep"`` — stay in the current phase, no duration change.
        ``"extend"`` — stay in the current phase but bump its remaining
        green by ``extend_seconds``.
        ``"switch"`` — move to ``target_phase`` (after the SUMO program's
        yellow/clearance) and give the new phase ``extend_seconds`` of
        green if positive.
    extend_seconds:
        Additional green to grant. Only meaningful for ``"extend"`` /
        ``"switch"``. Always non-negative.
    target_phase:
        Required for ``"switch"``. Index into the SUMO TLS program.
    """

    action: Literal["keep", "switch", "extend"]
    extend_seconds: float = 0.0
    target_phase: int | None = None

    def __post_init__(self) -> None:
        if self.action == "switch" and self.target_phase is None:
            raise ValueError("PolicyDecision(action='switch') requires target_phase")
        if self.extend_seconds < 0:
            raise ValueError("extend_seconds must be >= 0")


@runtime_checkable
class SignalPolicy(Protocol):
    """Structural contract every adaptive policy must satisfy."""

    name: str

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
        """Return what to do this tick.

        Parameters
        ----------
        tls_id:
            SUMO traffic-light ID. Forwarded for logging / multi-TLS
            policies; single-TLS policies can ignore it.
        current_phase:
            Index of the currently active phase in the SUMO TLS program.
        phase_elapsed_s:
            Seconds since the current phase began. Used by policies to
            enforce ``min_green``.
        predictions:
            Per-approach predicted demand (e.g. veh/5-min). May be empty
            when the prediction service is unreachable.
        queues:
            Per-approach halted-vehicle counts at the stop line.
        flows:
            Per-approach instantaneous vehicle counts on the approach lanes.
        """
        ...


class FixedTimePolicy:
    """Baseline policy that never alters the program — always returns ``keep``.

    Used as a control in A/B comparisons and as a sanity check that the
    TraCI loop wiring is correct.
    """

    name = "fixed-time"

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
        return PolicyDecision(action="keep")
