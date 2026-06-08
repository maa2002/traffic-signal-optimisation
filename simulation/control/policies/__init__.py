"""Adaptive signal-control policies for the SUMO simulation (TT-70).

The ``policies`` package is *pure logic* — no SUMO/TraCI imports. The
TraCI loop (see ``simulation/control/predict_driven.py`` and the
upcoming TT-71 TraCI runner) is responsible for sampling queue/flow
state, calling a policy's ``decide(...)`` method, and applying the
returned :class:`PolicyDecision` to the live signal program.
"""

from __future__ import annotations

from simulation.control.policies.base import (
    FixedTimePolicy,
    PolicyDecision,
    SignalPolicy,
)
from simulation.control.policies.max_pressure import MaxPressurePolicy
from simulation.control.policies.predictive_max_pressure import (
    PredictiveMaxPressurePolicy,
)
from simulation.control.policies.proportional import ProportionalPolicy
from simulation.control.policies.sotl import SOTLPolicy

__all__ = [
    "FixedTimePolicy",
    "MaxPressurePolicy",
    "PolicyDecision",
    "PredictiveMaxPressurePolicy",
    "ProportionalPolicy",
    "SOTLPolicy",
    "SignalPolicy",
]
