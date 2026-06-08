"""Prediction-driven adaptive signal control via TraCI + FastAPI.

The control loop is policy-pluggable (TT-71). Every ``DECISION_INTERVAL_S``
simulated seconds we:

  1. Observe per-approach state (queue, flow proxy) directly from TraCI.
  2. For policies that need predictions, POST one ``/predict`` call per
     approach (4 calls total), each carrying the *current observed* lane
     stats for that approach (canonical schema mirrors
     ``tests/test_api.py``'s ``VALID_PAYLOAD``).
  3. Hand the dicts to ``policy.decide(...)`` and translate the returned
     :class:`PolicyDecision` into the appropriate TraCI call.

Graceful degradation: if the API is unreachable or every per-approach
predict call fails, the loop behaves as the fixed-time baseline regardless
of the chosen policy (most smart policies fall back to ``keep`` when
``predictions`` is empty).
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import requests
import sumolib
import traci
from loguru import logger

# ── Tunables ─────────────────────────────────────────────────────────────────

DECISION_INTERVAL_S: int = 60
HIGH_FLOW_THRESHOLD: float = 100.0  # veh/5-min — naive policy's extend trigger
GREEN_EXTENSION_S: float = 10.0
DEFAULT_STATION_ID: int = 717045
REQUEST_TIMEOUT_S: float = 1.5

# Compass-ordered approach directions. Index doubles as the offset added to
# ``DEFAULT_STATION_ID`` when constructing per-approach /predict payloads.
APPROACH_DIRS: tuple[str, ...] = ("N", "S", "E", "W")

PolicyName = Literal[
    "fixed",
    "naive",
    "max-pressure",
    "proportional",
    "predictive-max-pressure",
    "sotl",
]
DEFAULT_POLICY: PolicyName = "naive"

# Short-name → class-name registry for policies that live in
# ``simulation.control.policies``. ``fixed`` and ``naive`` are in-module and
# bypass this map (see :func:`_load_policy`).
_POLICIES: dict[str, str] = {
    "max-pressure": "MaxPressurePolicy",
    "proportional": "ProportionalPolicy",
    "predictive-max-pressure": "PredictiveMaxPressurePolicy",
    "sotl": "SOTLPolicy",
}


# ── Local policy contract ────────────────────────────────────────────────────
#
# The full ``SignalPolicy`` Protocol + concrete smart policies live in
# ``simulation.control.policies.*`` (delivered by TT-70 on a separate branch).
# We keep a *minimal* mirror of the agreed types here so this module is
# importable + testable in isolation. The ``decide`` keyword-argument names
# (predictions, queues, flows, current_phase, phase_elapsed_s, tls_id) are the
# wire contract — both branches must agree.


@dataclass
class PolicyDecision:
    """What a :class:`SignalPolicy` returns to the TraCI control loop.

    - ``action="keep"``: do nothing this tick.
    - ``action="switch"``: ``setPhase(tls_id, target_phase)``.
    - ``action="extend"``: ``setPhaseDuration(tls_id, extend_seconds)``.
    """

    action: Literal["keep", "switch", "extend"]
    target_phase: int | None = None
    extend_seconds: float | None = None
    reason: str = ""


@dataclass
class _FixedTimePolicy:
    """Do nothing — let SUMO's static program drive the lights."""

    name: str = "fixed"

    def decide(self, **_: Any) -> PolicyDecision:  # noqa: D401 - trivial
        return PolicyDecision(action="keep", reason="fixed-time")


@dataclass
class _NaivePredictPolicy:
    """Original TT-68 behaviour: extend green when total predicted flow is high.

    Sums all per-approach predictions. When the total exceeds
    :data:`HIGH_FLOW_THRESHOLD`, extends the currently-green phase by
    :data:`GREEN_EXTENSION_S`. Emits ``keep`` when no prediction is
    available, so the fixed-time program runs underneath.
    """

    threshold: float = HIGH_FLOW_THRESHOLD
    extend_seconds: float = GREEN_EXTENSION_S
    name: str = "naive"

    def decide(
        self,
        *,
        predictions: dict[str, float] | None = None,
        **_: Any,
    ) -> PolicyDecision:
        if not predictions:
            return PolicyDecision(action="keep", reason="no prediction")
        total = sum(predictions.values())
        if total >= self.threshold:
            return PolicyDecision(
                action="extend",
                extend_seconds=self.extend_seconds,
                reason=f"sum_pred={total:.1f}",
            )
        return PolicyDecision(action="keep", reason=f"sum_pred={total:.1f}")


def _load_policy(name: PolicyName) -> Any:
    """Instantiate a policy by short name.

    ``fixed`` and ``naive`` are implemented in-module so this branch is
    self-contained. ``max-pressure`` and ``proportional`` are pulled lazily
    from :mod:`simulation.control.policies` (TT-70). If that import fails
    we degrade to :class:`_FixedTimePolicy` and log a warning — keeps the
    harness CI-runnable before the policies branch lands.
    """
    if name == "fixed":
        return _FixedTimePolicy()
    if name == "naive":
        return _NaivePredictPolicy()
    if name in _POLICIES:
        try:
            import simulation.control.policies as _policies  # type: ignore  # noqa: F401
        except ImportError:
            logger.warning(
                "simulation.control.policies unavailable — '{}' falls back to "
                "fixed-time. Merge TT-70 to enable.",
                name,
            )
            return _FixedTimePolicy()
        cls_name = _POLICIES[name]
        cls = getattr(_policies, cls_name, None)
        if cls is None:
            logger.warning("'{}' not exported from simulation.control.policies", cls_name)
            return _FixedTimePolicy()
        return cls()
    raise ValueError(f"unknown policy: {name!r}")


def _policy_uses_predictions(name: PolicyName) -> bool:
    # SOTL is queue-only — it never reads the prediction dict. Every other
    # smart policy benefits from (or actively requires) predictions.
    return name in {"naive", "max-pressure", "proportional", "predictive-max-pressure"}


# ── Helpers ──────────────────────────────────────────────────────────────────


@dataclass
class _ApiState:
    base_url: str
    available: bool = True
    failures: int = 0

    @property
    def predict_url(self) -> str:
        return self.base_url.rstrip("/") + "/predict"


@dataclass
class _Approach:
    """Bundle of TraCI lane IDs that form one compass-direction approach."""

    direction: str  # one of APPROACH_DIRS
    station_id: int
    lanes: list[str] = field(default_factory=list)


def _approach_lanes(tls_id: str) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for lane in traci.trafficlight.getControlledLanes(tls_id):
        if lane not in seen:
            seen.add(lane)
            out.append(lane)
    return out


def _group_lanes_by_direction(lanes: list[str]) -> dict[str, list[str]]:
    """Group controlled lanes into the four compass approaches.

    Matches edge names produced by :mod:`simulation.scenario`'s
    netgenerate-grid scenario: ``top0A0`` / ``bottom0A0`` / ``right0A0`` /
    ``left0A0`` correspond to N/S/E/W approaches respectively. Falls back to
    even-quartile partitioning if those substrings aren't found.
    """
    buckets: dict[str, list[str]] = {d: [] for d in APPROACH_DIRS}
    mapping = {
        "top0": "N",
        "bottom0": "S",
        "right0": "E",
        "left0": "W",
    }
    matched = False
    for lane in lanes:
        for edge_prefix, direction in mapping.items():
            if lane.startswith(edge_prefix):
                buckets[direction].append(lane)
                matched = True
                break
    if not matched and lanes:
        n = len(lanes)
        for i, lane in enumerate(lanes):
            buckets[APPROACH_DIRS[i * 4 // n]].append(lane)
    return buckets


def _sum_halting(lanes: list[str]) -> int:
    return sum(traci.lane.getLastStepHaltingNumber(lane) for lane in lanes)


def _observe_approach_features(lanes: list[str]) -> dict[str, float]:
    """Per-approach (speed_kmh, flow_proxy_veh_per_5min, occupancy) snapshot."""
    if not lanes:
        return {"speed": 50.0, "flow": 0.0, "occupancy": 0.0}
    speeds = [traci.lane.getLastStepMeanSpeed(lane) for lane in lanes]
    counts = [traci.lane.getLastStepVehicleNumber(lane) for lane in lanes]
    occupancies = [traci.lane.getLastStepOccupancy(lane) for lane in lanes]
    speed_kmh = max(0.0, min(150.0, sum(speeds) / len(speeds) * 3.6))
    flow_proxy = float(sum(counts)) * 5.0  # rough up-scaling to 5-min equivalents
    occ = max(0.0, min(1.0, sum(occupancies) / len(occupancies)))
    return {"speed": speed_kmh, "flow": flow_proxy, "occupancy": occ}


def _call_predict(api: _ApiState, payload: dict[str, Any]) -> float | None:
    """POST to /predict. Returns predicted flow or None on any failure."""
    if not api.available:
        return None
    try:
        resp = requests.post(api.predict_url, json=payload, timeout=REQUEST_TIMEOUT_S)
    except requests.RequestException as exc:
        api.failures += 1
        if api.failures >= 3:
            api.available = False
            logger.warning("API unreachable after {} attempts — disabling.", api.failures)
        else:
            logger.debug("API request error: {}", exc)
        return None
    if resp.status_code != 200:
        api.failures += 1
        if resp.status_code in {502, 503, 504} and api.failures >= 3:
            api.available = False
            logger.warning("API degraded ({}). Falling back to fixed-time.", resp.status_code)
        return None
    try:
        return float(resp.json()["predicted_flow"])
    except (KeyError, ValueError, TypeError):
        return None


def _predict_all_approaches(
    api: _ApiState,
    approaches: list[_Approach],
) -> dict[str, float]:
    """One /predict call per approach. Returns only successful predictions."""
    out: dict[str, float] = {}
    if not api.available:
        return out
    for ap in approaches:
        features = _observe_approach_features(ap.lanes)
        payload = {
            "station_id": ap.station_id,
            "speed": features["speed"],
            "flow": features["flow"],
            "occupancy": features["occupancy"],
        }
        pred = _call_predict(api, payload)
        if pred is not None:
            out[ap.direction] = pred
    return out


def _dominant_approach_lane(lanes: list[str]) -> str | None:
    if not lanes:
        return None
    return max(lanes, key=lambda lane: traci.lane.getLastStepHaltingNumber(lane))


def _apply_extend(tls_id: str, lanes: list[str], extend_seconds: float) -> bool:
    """Extend the green phase of the dominant approach. Returns True on success."""
    dom = _dominant_approach_lane(lanes)
    if dom is None:
        return False
    state = traci.trafficlight.getRedYellowGreenState(tls_id)
    controlled = traci.trafficlight.getControlledLanes(tls_id)
    green_for_lane = any(
        lane == dom and state[i].lower() == "g" for i, lane in enumerate(controlled)
    )
    if not green_for_lane:
        return False
    remaining = traci.trafficlight.getNextSwitch(tls_id) - traci.simulation.getTime()
    new_duration = max(remaining, 0.0) + float(extend_seconds)
    traci.trafficlight.setPhaseDuration(tls_id, new_duration)
    return True


def _api_reachable(base_url: str) -> bool:
    try:
        resp = requests.get(base_url.rstrip("/") + "/health", timeout=REQUEST_TIMEOUT_S)
        return resp.status_code == 200
    except requests.RequestException:
        return False


def run_predict_driven(
    cfg_path: Path,
    out_csv: Path,
    api_url: str = "http://127.0.0.1:8000",
    policy: PolicyName = DEFAULT_POLICY,
) -> dict[str, float]:
    """Run the scenario under the named adaptive policy.

    The per-tick logic is identical across policies — only ``decide()`` and
    its inputs differ. When the API is unreachable the loop still runs but
    feeds an empty ``predictions`` dict to the policy, which causes most
    smart policies to fall back to ``keep`` (i.e. effectively fixed-time).

    Parameters
    ----------
    cfg_path:
        SUMO config (``.sumocfg``) path.
    out_csv:
        Destination metrics CSV — same schema as :func:`baseline.run_baseline`.
    api_url:
        FastAPI base URL exposing ``/predict``.
    policy:
        One of ``"fixed" | "naive" | "max-pressure" | "proportional"``.
    """
    if policy not in {"fixed", "naive", *_POLICIES}:
        raise ValueError(f"unknown policy: {policy!r}")

    out_csv = Path(out_csv)
    out_csv.parent.mkdir(parents=True, exist_ok=True)

    policy_obj = _load_policy(policy)
    uses_predictions = _policy_uses_predictions(policy)

    api = _ApiState(base_url=api_url)
    if uses_predictions:
        api.available = _api_reachable(api_url)
        if not api.available:
            logger.warning(
                "API at {} not reachable — '{}' policy will run fixed-time-equivalent.",
                api_url,
                policy,
            )
    else:
        api.available = False  # fixed policy never calls the API

    sumo_bin = sumolib.checkBinary("sumo")
    traci.start([sumo_bin, "-c", str(cfg_path), "--no-step-log", "--no-warnings"])

    rows: list[dict[str, float]] = []
    cumulative_arrived = 0
    cumulative_departed = 0
    entry_times: dict[str, float] = {}
    total_travel_time = 0.0
    completed = 0
    decisions = 0
    extensions = 0
    switches = 0

    try:
        tls_ids = traci.trafficlight.getIDList()
        if not tls_ids:
            logger.warning("No TLS in scenario — predict-driven degenerate.")
            return {"mean_queue": 0.0, "mean_delay": 0.0, "throughput": 0.0}
        tls_id = tls_ids[0]
        lanes = _approach_lanes(tls_id)
        by_dir = _group_lanes_by_direction(lanes)
        approaches = [
            _Approach(direction=d, station_id=DEFAULT_STATION_ID + i, lanes=by_dir[d])
            for i, d in enumerate(APPROACH_DIRS)
        ]
        logger.info(
            "predict-driven: policy='{}' TLS={} lanes={} approaches={} api_reachable={}",
            policy,
            tls_id,
            len(lanes),
            {d: len(by_dir[d]) for d in APPROACH_DIRS},
            api.available,
        )

        next_decision_t = 0.0
        last_phase = traci.trafficlight.getPhase(tls_id)
        phase_started_t = 0.0

        while traci.simulation.getMinExpectedNumber() > 0:
            traci.simulationStep()
            t = traci.simulation.getTime()

            for vid in traci.simulation.getDepartedIDList():
                entry_times[vid] = t
            cumulative_departed += traci.simulation.getDepartedNumber()
            for vid in traci.simulation.getArrivedIDList():
                if vid in entry_times:
                    total_travel_time += t - entry_times.pop(vid)
                    completed += 1
            cumulative_arrived += traci.simulation.getArrivedNumber()

            cur_phase = traci.trafficlight.getPhase(tls_id)
            if cur_phase != last_phase:
                phase_started_t = t
                last_phase = cur_phase

            if t >= next_decision_t:
                next_decision_t = t + DECISION_INTERVAL_S
                decisions += 1

                predictions: dict[str, float] = {}
                if uses_predictions and api.available:
                    predictions = _predict_all_approaches(api, approaches)
                queues = {ap.direction: _sum_halting(ap.lanes) for ap in approaches}
                flows = {
                    ap.direction: _observe_approach_features(ap.lanes)["flow"]
                    for ap in approaches
                }

                try:
                    decision = policy_obj.decide(
                        predictions=predictions,
                        queues=queues,
                        flows=flows,
                        current_phase=cur_phase,
                        phase_elapsed_s=t - phase_started_t,
                        tls_id=tls_id,
                    )
                except TypeError:
                    # Allow policies whose ``decide`` only accepts a subset.
                    decision = policy_obj.decide(
                        predictions=predictions, queues=queues, flows=flows
                    )

                if decision.action == "switch" and decision.target_phase is not None:
                    traci.trafficlight.setPhase(tls_id, int(decision.target_phase))
                    switches += 1
                elif decision.action == "extend":
                    secs = (
                        float(decision.extend_seconds)
                        if decision.extend_seconds is not None
                        else GREEN_EXTENSION_S
                    )
                    if _apply_extend(tls_id, lanes, secs):
                        extensions += 1

            queue = _sum_halting(lanes)
            mean_delay_so_far = (total_travel_time / completed) if completed > 0 else 0.0
            rows.append(
                {
                    "t": t,
                    "queue": queue,
                    "cumulative_arrived": cumulative_arrived,
                    "cumulative_departed": cumulative_departed,
                    "mean_travel_time": mean_delay_so_far,
                }
            )
    finally:
        traci.close()

    with out_csv.open("w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "t",
                "queue",
                "cumulative_arrived",
                "cumulative_departed",
                "mean_travel_time",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    summary: dict[str, float] = {
        "mean_queue": (sum(r["queue"] for r in rows) / len(rows)) if rows else 0.0,
        "mean_delay": (total_travel_time / completed) if completed > 0 else 0.0,
        "throughput": float(rows[-1]["cumulative_arrived"]) if rows else 0.0,
        "decisions": float(decisions),
        "extensions": float(extensions),
        "switches": float(switches),
    }
    logger.info(
        "predict-driven done: policy='{}' decisions={} extensions={} switches={} "
        "mean_queue={:.2f} mean_delay={:.2f}s throughput={:.0f}",
        policy,
        decisions,
        extensions,
        switches,
        summary["mean_queue"],
        summary["mean_delay"],
        summary["throughput"],
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    """CLI: run a single policy leg.

    ``python -m simulation.control.predict_driven --policy naive --cfg path/to.sumocfg``
    """
    import argparse

    parser = argparse.ArgumentParser(description="Run one policy leg on a SUMO scenario.")
    parser.add_argument("--cfg", type=Path, required=True, help="Path to .sumocfg")
    parser.add_argument(
        "--policy",
        choices=["fixed", "naive", *_POLICIES],
        default=DEFAULT_POLICY,
    )
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument(
        "--out-csv",
        type=Path,
        default=Path("reports/simulation/predict_driven_metrics.csv"),
    )
    args = parser.parse_args(argv)
    run_predict_driven(args.cfg, args.out_csv, api_url=args.api_url, policy=args.policy)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
