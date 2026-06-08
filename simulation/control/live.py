"""Headless TraCI streaming generator for in-browser visualisation (TT-72).

Runs two SUMO simulations side-by-side in lockstep, both using the *headless*
``sumo`` binary (never ``sumo-gui`` — no external windows). Each call to the
generator yields a snapshot dict containing vehicle positions, signal state
and a small running counter. The Streamlit dashboard ``Signal Control`` tab
renders these via Plotly so the user sees vehicles moving inside the page.

Design notes
------------
* Two TraCI labels are used (``left`` for fixed-time baseline, ``right`` for
  the chosen smart policy) so both runs share a process but stay isolated.
* Smart-side adaptive control kicks in every ``DECISION_INTERVAL_S`` simulated
  seconds. If the project's ``simulation.control.policies`` module is on the
  path (TT-70 stream), the requested policy callable is dispatched; otherwise
  we fall back to the in-tree ``predict_driven`` heuristic, so the demo works
  even when the policies module has not yet been merged.
* If the FastAPI ``/predict`` endpoint is unreachable, the smart side
  silently degrades to fixed-time. The visual still works without the API.
* No screenshots, no GUI binaries, no subprocess spawning.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import requests
import sumolib
import traci
from loguru import logger

from simulation.scenario import build_scenario

# ── Tunables ────────────────────────────────────────────────────────────────

DECISION_INTERVAL_S: int = 15
HIGH_FLOW_THRESHOLD: float = 100.0
GREEN_EXTENSION_S: float = 10.0
DEFAULT_STATION_ID: int = 717045
REQUEST_TIMEOUT_S: float = 1.5
EMPTY_STEP_CEILING: int = 30  # stop if both sims report zero vehicles this long


# ── Label helpers ───────────────────────────────────────────────────────────


class _Conn:
    """Thin wrapper around a TraCI connection on a named label."""

    def __init__(self, label: str) -> None:
        self.label = label
        self._conn = traci.getConnection(label)

    def step(self) -> None:
        self._conn.simulationStep()

    @property
    def time(self) -> float:
        return float(self._conn.simulation.getTime())

    @property
    def expected(self) -> int:
        return int(self._conn.simulation.getMinExpectedNumber())

    def vehicle_ids(self) -> list[str]:
        return list(self._conn.vehicle.getIDList())

    def vehicle_state(self, vid: str, origin: tuple[float, float] = (0.0, 0.0)) -> dict[str, Any]:
        x, y = self._conn.vehicle.getPosition(vid)
        speed = float(self._conn.vehicle.getSpeed(vid))
        angle = float(self._conn.vehicle.getAngle(vid))
        try:
            kind = str(self._conn.vehicle.getTypeID(vid))
        except Exception:  # noqa: BLE001
            kind = "car"
        return {
            "id": vid,
            "x": float(x) - origin[0],
            "y": float(y) - origin[1],
            "speed": speed,
            "angle": angle,
            "kind": kind,
        }

    def junction_position(self, junction_id: str) -> tuple[float, float]:
        x, y = self._conn.junction.getPosition(junction_id)
        return float(x), float(y)

    def lane_halting(self, lane: str) -> int:
        return int(self._conn.lane.getLastStepHaltingNumber(lane))

    def lane_mean_speed(self, lane: str) -> float:
        return float(self._conn.lane.getLastStepMeanSpeed(lane))

    def lane_count(self, lane: str) -> int:
        return int(self._conn.lane.getLastStepVehicleNumber(lane))

    def lane_occupancy(self, lane: str) -> float:
        return float(self._conn.lane.getLastStepOccupancy(lane))

    def lane_shape(self, lane: str) -> list[tuple[float, float]]:
        return [(float(x), float(y)) for x, y in self._conn.lane.getShape(lane)]

    def tls_ids(self) -> list[str]:
        return list(self._conn.trafficlight.getIDList())

    def tls_controlled_lanes(self, tls_id: str) -> list[str]:
        return list(self._conn.trafficlight.getControlledLanes(tls_id))

    def tls_state(self, tls_id: str) -> str:
        return str(self._conn.trafficlight.getRedYellowGreenState(tls_id))

    def tls_phase(self, tls_id: str) -> int:
        return int(self._conn.trafficlight.getPhase(tls_id))

    def tls_next_switch(self, tls_id: str) -> float:
        return float(self._conn.trafficlight.getNextSwitch(tls_id))

    def tls_set_phase_duration(self, tls_id: str, duration: float) -> None:
        self._conn.trafficlight.setPhaseDuration(tls_id, duration)

    def tls_set_phase(self, tls_id: str, phase_index: int) -> None:
        self._conn.trafficlight.setPhase(tls_id, phase_index)

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception as exc:  # noqa: BLE001
            logger.debug("TraCI close ({}) raised: {}", self.label, exc)


# ── Approach geometry ───────────────────────────────────────────────────────


def _dedup_lanes(lanes: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for lane in lanes:
        if lane not in seen:
            seen.add(lane)
            out.append(lane)
    return out


def _approach_stop_positions(
    conn: _Conn, tls_id: str
) -> dict[str, tuple[float, float]]:
    """For each controlled lane, return the (x, y) of the lane's downstream end.

    The downstream end of an incoming lane is the stop line — the natural
    place to render a signal head in the visualisation.
    """
    out: dict[str, tuple[float, float]] = {}
    for lane in _dedup_lanes(conn.tls_controlled_lanes(tls_id)):
        shape = conn.lane_shape(lane)
        if shape:
            out[lane] = shape[-1]
    return out


# ── API plumbing ────────────────────────────────────────────────────────────


def _api_reachable(api_url: str) -> bool:
    try:
        resp = requests.get(api_url.rstrip("/") + "/health", timeout=REQUEST_TIMEOUT_S)
        return resp.status_code == 200
    except requests.RequestException:
        return False


def _observe_features(conn: _Conn, lanes: list[str]) -> dict[str, float]:
    if not lanes:
        return {"speed": 50.0, "flow": 100.0, "occupancy": 0.1}
    speeds = [conn.lane_mean_speed(lane) for lane in lanes]
    counts = [conn.lane_count(lane) for lane in lanes]
    occupancies = [conn.lane_occupancy(lane) for lane in lanes]
    speed_kmh = max(0.0, min(150.0, sum(speeds) / len(speeds) * 3.6))
    flow_proxy = float(sum(counts)) * 5.0
    occ = max(0.0, min(1.0, sum(occupancies) / len(occupancies)))
    return {"speed": speed_kmh, "flow": flow_proxy, "occupancy": occ}


def _call_predict(api_url: str, features: dict[str, float]) -> float | None:
    payload: dict[str, Any] = {
        "station_id": DEFAULT_STATION_ID,
        "speed": features["speed"],
        "flow": features["flow"],
        "occupancy": features["occupancy"],
    }
    try:
        resp = requests.post(
            api_url.rstrip("/") + "/predict",
            json=payload,
            timeout=REQUEST_TIMEOUT_S,
        )
    except requests.RequestException:
        return None
    if resp.status_code != 200:
        return None
    try:
        return float(resp.json()["predicted_flow"])
    except (KeyError, ValueError, TypeError):
        return None


# ── Policy dispatch ─────────────────────────────────────────────────────────
#
# Mirrors the registry + per-approach contract from `predict_driven.py`. The
# previous `_resolve_policy` did `name.replace("-", "_")` against the
# `policies` package, which resolved to a *module* (e.g. `policies.max_pressure`)
# whose `callable(...)` is False — so every smart policy silently fell back
# to the naive heuristic.

APPROACH_DIRS: tuple[str, ...] = ("N", "S", "E", "W")
_APPROACH_EDGE_PREFIX = {"top0": "N", "bottom0": "S", "right0": "E", "left0": "W"}

# SUMO's netgenerate emits a 4-phase program (G/y/G/y); policies under
# `simulation.control.policies` only know logical green phases {0, 1}.
# Map between the two so we can call the policy with a logical phase and
# translate `target_phase` back to a SUMO index when applying a switch.
_SUMO_TO_LOGICAL: dict[int, int] = {0: 0, 2: 1}
_LOGICAL_TO_SUMO: dict[int, int] = {0: 0, 1: 2}

_POLICY_CLASS_NAMES: dict[str, str] = {
    "max-pressure": "MaxPressurePolicy",
    "proportional": "ProportionalPolicy",
    "predictive-max-pressure": "PredictiveMaxPressurePolicy",
    "sotl": "SOTLPolicy",
}

_PREDICTION_POLICIES: frozenset[str] = frozenset(
    {"naive", "max-pressure", "proportional", "predictive-max-pressure"}
)


def _load_policy(name: str):  # noqa: ANN202 — concrete policy class or None
    """Instantiate a policy from the `policies` package by short name.

    Returns the in-package `FixedTimePolicy` for "fixed"/"fixed-time", a
    concrete smart-policy instance for entries in `_POLICY_CLASS_NAMES`,
    or `None` for "naive" (handled by the in-module fallback) and on any
    import / lookup failure.
    """
    if name in ("fixed", "fixed-time"):
        try:
            from simulation.control.policies import FixedTimePolicy  # noqa: PLC0415

            return FixedTimePolicy()
        except ImportError:
            return None
    if name == "naive":
        return None
    cls_name = _POLICY_CLASS_NAMES.get(name)
    if cls_name is None:
        return None
    try:
        from simulation.control import policies as _policies  # noqa: PLC0415
    except ImportError:
        return None
    cls = getattr(_policies, cls_name, None)
    if cls is None:
        return None
    try:
        return cls()
    except Exception as exc:  # noqa: BLE001
        logger.warning("policy {} construction failed: {}", name, exc)
        return None


def _group_lanes_by_direction(lanes: list[str]) -> dict[str, list[str]]:
    """Bucket the TLS's controlled lanes by compass approach.

    Edge IDs from netgenerate-grid: top0A0 → N, bottom0A0 → S,
    right0A0 → E, left0A0 → W. Falls back to even-quartile partition
    if those prefixes aren't found (e.g. a different scenario builder).
    """
    buckets: dict[str, list[str]] = {d: [] for d in APPROACH_DIRS}
    matched = False
    for lane in lanes:
        for prefix, direction in _APPROACH_EDGE_PREFIX.items():
            if lane.startswith(prefix):
                buckets[direction].append(lane)
                matched = True
                break
    if not matched and lanes:
        n = len(lanes)
        for i, lane in enumerate(lanes):
            buckets[APPROACH_DIRS[i * 4 // n]].append(lane)
    return buckets


def _approach_queues(conn: _Conn, lanes_by_dir: dict[str, list[str]]) -> dict[str, int]:
    return {d: sum(conn.lane_halting(lane) for lane in lns) for d, lns in lanes_by_dir.items()}


def _approach_flows(conn: _Conn, lanes_by_dir: dict[str, list[str]]) -> dict[str, int]:
    return {d: sum(conn.lane_count(lane) for lane in lns) for d, lns in lanes_by_dir.items()}


def _predict_per_approach(
    api_url: str, conn: _Conn, lanes_by_dir: dict[str, list[str]]
) -> dict[str, float]:
    """One /predict call per approach. Returns only successful predictions."""
    out: dict[str, float] = {}
    for direction, lns in lanes_by_dir.items():
        if not lns:
            continue
        features = _observe_features(conn, lns)
        pred = _call_predict(api_url, features)
        if pred is not None:
            out[direction] = pred
    return out


def _apply_decision(
    conn: _Conn,
    tls_id: str,
    decision,  # noqa: ANN001 — duck-typed PolicyDecision
    current_sumo_phase: int,
    sim_time: float,
) -> tuple[bool, bool]:
    """Translate a PolicyDecision to TraCI calls. Returns (switched, extended).

    Switches route through the intermediate yellow phase so SUMO runs proper
    clearance instead of jumping green→green. The 4-phase program from
    `simulation.scenario` cycles 0(GNS)→1(yNS)→2(GEW)→3(yEW)→0, so the
    yellow that clears the current green is always (current_phase + 1) % 4
    and SUMO advances from it to the next programmed green automatically.
    """
    if decision.action == "switch" and decision.target_phase is not None:
        target_sumo = _LOGICAL_TO_SUMO.get(int(decision.target_phase))
        if target_sumo is None or target_sumo == current_sumo_phase:
            return False, False
        # Force advance through the yellow that clears the current green.
        # SUMO will naturally cycle yellow → next green from there.
        yellow_phase = (current_sumo_phase + 1) % 4
        conn.tls_set_phase(tls_id, yellow_phase)
        return True, False
    if decision.action == "extend":
        remaining = max(conn.tls_next_switch(tls_id) - sim_time, 0.0)
        extra = float(decision.extend_seconds or 0.0)
        if extra > 0:
            conn.tls_set_phase_duration(tls_id, remaining + extra)
            return False, True
    return False, False


def _naive_extend_if_high_flow(
    conn: _Conn, tls_id: str, lanes: list[str], predicted: float | None
) -> bool:
    """Original TT-68 behaviour for the "naive" policy: extend green when the
    aggregate prediction crosses HIGH_FLOW_THRESHOLD. Returns True on extend."""
    if predicted is None or predicted < HIGH_FLOW_THRESHOLD or not lanes:
        return False
    state = conn.tls_state(tls_id)
    controlled = conn.tls_controlled_lanes(tls_id)
    dominant = max(lanes, key=lambda lane: conn.lane_halting(lane))
    green_for_dominant = any(
        lane == dominant and state[i].lower() == "g" for i, lane in enumerate(controlled)
    )
    if not green_for_dominant:
        return False
    remaining = max(conn.tls_next_switch(tls_id) - conn.time, 0.0)
    conn.tls_set_phase_duration(tls_id, remaining + GREEN_EXTENSION_S)
    return True


# ── Main generator ──────────────────────────────────────────────────────────


def _start_label(
    cfg_path: Path,
    label: str,
    *,
    sumo_bin: str,
    seed: int,
) -> _Conn:
    traci.start(
        [
            sumo_bin,
            "-c",
            str(cfg_path),
            "--no-step-log",
            "--no-warnings",
            "--seed",
            str(seed),
            "--quit-on-end",
        ],
        label=label,
    )
    return _Conn(label)


def _scenario_dir(seed: int, rush_hour: bool, duration_s: int) -> Path:
    suffix = "rush" if rush_hour else "calm"
    name = f"live-{suffix}-{duration_s}s-seed{seed}"
    return Path(__file__).resolve().parents[1] / "runs" / name


def iter_paired(
    *,
    duration_s: int = 180,
    api_url: str = "http://127.0.0.1:8000",
    seed: int = 42,
    rush_hour: bool = True,
    policy: str = "max-pressure",
) -> Iterator[dict[str, Any]]:
    """Stream paired (baseline, smart) SUMO snapshots for in-browser rendering.

    The baseline always runs under the default fixed-time signal program; the
    smart side applies ``policy`` (max-pressure / proportional / naive). Both
    runs use the same seed, scenario and demand, so the rendered side-by-side
    panes are directly comparable.

    Yielded payload schema::

        {
          "step": int,
          "baseline": {
              "vehicles": [{"id", "x", "y", "speed", "angle"}, ...],
              "queue_total": int,
              "signal_state": str,   # raw RYG string from TraCI
              "phase": int,
              "controlled_lanes": [str, ...],
              "stop_positions": {lane: (x, y)},
          },
          "smart": {... same shape ...},
          "decisions": int,
          "improvements": {"queue_pct": float},
          "api_available": bool,
          "policy": str,
        }

    Both labels are closed in a ``finally`` block so callers can break out of
    the iterator without leaking SUMO processes.
    """
    out_dir = _scenario_dir(seed, rush_hour, duration_s)
    paths = build_scenario(
        out_dir, seed=seed, duration_s=duration_s, rush_hour=rush_hour
    )
    cfg_path = paths["cfg"]

    sumo_bin = sumolib.checkBinary("sumo")  # headless — explicitly not sumo-gui
    api_available = _api_reachable(api_url)
    if not api_available:
        logger.warning(
            "live: /predict at {} unreachable — predictive policies will run "
            "queue-only or degrade to fixed-time.",
            api_url,
        )
    # SOTL is queue-only — it must keep running even when the API is down.
    # Other smart policies degrade gracefully when `predictions={}` is passed.
    policy_obj = _load_policy(policy)
    policy_uses_predictions = policy in _PREDICTION_POLICIES

    left = _start_label(cfg_path, "live_left", sumo_bin=sumo_bin, seed=seed)
    try:
        right = _start_label(cfg_path, "live_right", sumo_bin=sumo_bin, seed=seed)
    except Exception:
        left.close()
        raise

    decisions = 0
    cum_queue_baseline = 0
    cum_queue_smart = 0
    empty_streak = 0

    try:
        left_tls = left.tls_ids()
        right_tls = right.tls_ids()
        if not left_tls or not right_tls:
            logger.warning("live: no TLS in scenario — generator will not yield.")
            return
        left_id, right_id = left_tls[0], right_tls[0]
        left_lanes = _dedup_lanes(left.tls_controlled_lanes(left_id))
        right_lanes = _dedup_lanes(right.tls_controlled_lanes(right_id))
        right_lanes_by_dir = _group_lanes_by_direction(right_lanes)
        left_stops = _approach_stop_positions(left, left_id)
        right_stops = _approach_stop_positions(right, right_id)
        # netgenerate places a 1x1 grid junction at (grid_length, grid_length).
        # The deck.gl renderer assumes the junction sits at world (0, 0), so
        # we translate every vehicle / stop-line coord by minus the junction
        # offset before emitting frames.
        left_origin = left.junction_position(left_id)
        right_origin = right.junction_position(right_id)
        left_stops = {d: (x - left_origin[0], y - left_origin[1]) for d, (x, y) in left_stops.items()}
        right_stops = {d: (x - right_origin[0], y - right_origin[1]) for d, (x, y) in right_stops.items()}

        # Warm up both sims so the first frame the user sees already has
        # vehicles populating the approaches and a queue at the red signal.
        # Approach length is 200 m and departSpeed≈13 m/s, so a vehicle
        # emitted at t=0 only reaches the stop line at t≈15s. We fast-forward
        # 70 sim seconds (no frames yielded) — TraCI runs as fast as it can
        # in a tight loop, ≈2-3s wall-clock total — then start yielding.
        warmup_steps = 70
        for _ in range(warmup_steps):
            if left.expected <= 0 and right.expected <= 0:
                break
            left.step()
            right.step()
        logger.info("live: warm-up complete ({} steps); now yielding frames", warmup_steps)

        step = 0
        next_decision_t = 0.0
        # Track phase changes on the smart side so policies see correct
        # `phase_elapsed_s` instead of always-zero.
        smart_last_sumo_phase = right.tls_phase(right_id)
        smart_phase_started_t = right.time
        extensions = 0
        switches = 0
        while left.expected > 0 or right.expected > 0:
            if step >= duration_s:
                break

            left.step()
            right.step()
            step += 1
            t = right.time

            left_vehicles = [left.vehicle_state(v, left_origin) for v in left.vehicle_ids()]
            right_vehicles = [right.vehicle_state(v, right_origin) for v in right.vehicle_ids()]

            left_queue = sum(left.lane_halting(lane) for lane in left_lanes)
            right_queue = sum(right.lane_halting(lane) for lane in right_lanes)
            cum_queue_baseline += left_queue
            cum_queue_smart += right_queue

            if not left_vehicles and not right_vehicles:
                empty_streak += 1
            else:
                empty_streak = 0
            if empty_streak >= EMPTY_STEP_CEILING:
                logger.info(
                    "live: {} consecutive empty steps — terminating early.",
                    EMPTY_STEP_CEILING,
                )
                break

            # Track smart-side phase transitions so policies see real
            # `phase_elapsed_s`. Must run every step, not just on decision ticks.
            cur_smart_sumo_phase = right.tls_phase(right_id)
            if cur_smart_sumo_phase != smart_last_sumo_phase:
                smart_phase_started_t = t
                smart_last_sumo_phase = cur_smart_sumo_phase

            if t >= next_decision_t:
                next_decision_t = t + DECISION_INTERVAL_S
                decisions += 1
                if policy_obj is not None:
                    logical_phase = _SUMO_TO_LOGICAL.get(cur_smart_sumo_phase)
                    if logical_phase is not None:
                        # Build per-approach observation dicts. Yellow phases
                        # are skipped (logical_phase is None) — the policy
                        # has nothing useful to say during clearance.
                        queues = _approach_queues(right, right_lanes_by_dir)
                        flows = _approach_flows(right, right_lanes_by_dir)
                        predictions: dict[str, float] = {}
                        if api_available and policy_uses_predictions:
                            predictions = _predict_per_approach(
                                api_url, right, right_lanes_by_dir
                            )
                        try:
                            decision = policy_obj.decide(
                                tls_id=right_id,
                                current_phase=logical_phase,
                                phase_elapsed_s=t - smart_phase_started_t,
                                predictions=predictions,
                                queues=queues,
                                flows=flows,
                            )
                        except Exception as exc:  # noqa: BLE001
                            logger.debug("policy {} raised: {}", policy, exc)
                            decision = None
                        if decision is not None:
                            switched, extended = _apply_decision(
                                right, right_id, decision, cur_smart_sumo_phase, t
                            )
                            if switched:
                                switches += 1
                            if extended:
                                extensions += 1
                elif policy == "naive":
                    # Naive: extend on aggregate-prediction threshold (TT-68 behaviour).
                    if api_available:
                        features = _observe_features(right, right_lanes)
                        predicted = _call_predict(api_url, features)
                        if _naive_extend_if_high_flow(
                            right, right_id, right_lanes, predicted
                        ):
                            extensions += 1

            queue_pct = 0.0
            if cum_queue_baseline > 0:
                queue_pct = (
                    (cum_queue_baseline - cum_queue_smart) / cum_queue_baseline * 100.0
                )

            yield {
                "step": step,
                "sim_time": t,
                "baseline": {
                    "vehicles": left_vehicles,
                    "queue_total": left_queue,
                    "signal_state": left.tls_state(left_id),
                    "phase": left.tls_phase(left_id),
                    "controlled_lanes": left_lanes,
                    "stop_positions": left_stops,
                },
                "smart": {
                    "vehicles": right_vehicles,
                    "queue_total": right_queue,
                    "signal_state": right.tls_state(right_id),
                    "phase": right.tls_phase(right_id),
                    "controlled_lanes": right_lanes,
                    "stop_positions": right_stops,
                },
                "decisions": decisions,
                "improvements": {"queue_pct": queue_pct},
                "api_available": api_available,
                "policy": policy,
            }
    finally:
        left.close()
        right.close()
