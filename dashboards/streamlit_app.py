"""Streamlit monitoring dashboard for tupletrouble-traffic (TT-61, TT-69).

Five tabs:
    * Live Predictions    — calls ``/predict`` against a configurable API URL
      and plots the prediction series with plotly.
    * Model Comparison    — discovers metrics JSON files under ``models/`` and
      renders a comparison table; falls back to an empty-state message.
    * Drift Status        — surfaces Evidently/KS drift output from
      ``reports/drift`` and ``src/monitoring``; tolerant of missing files.
    * Signal Control Demo — runs the SUMO comparison via
      ``scripts/run_simulation.py`` and renders the baseline-vs-predict-driven
      metrics + plot (TT-69).
    * System Health       — pings ``/health`` and shows degraded-model state,
      last drift snapshot timestamp, and uptime.

Run with:
    streamlit run dashboards/streamlit_app.py

All file access is defensive — the dashboard must not crash on a fresh
clone with no models, drift reports, or running API.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st
from loguru import logger

# When invoked via ``streamlit run dashboards/streamlit_app.py`` the file's
# parent dir is on ``sys.path`` but ``dashboards`` is not a package, so we
# import the sibling helper module by name.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _sim_viz  # noqa: E402

# Make repo root importable so ``simulation.control.live`` works regardless
# of CWD when Streamlit invokes the script.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simulation.control.live import iter_paired  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR = PROJECT_ROOT / "models"
REPORTS_DIR = PROJECT_ROOT / "reports"
DRIFT_DIR = REPORTS_DIR / "drift"
SIMULATION_REPORTS_DIR = REPORTS_DIR / "simulation"
SIMULATION_COMPARISON_PATH = SIMULATION_REPORTS_DIR / "comparison.json"
SIMULATION_FIGURE_PATH = SIMULATION_REPORTS_DIR / "comparison.png"
SIMULATION_SCRIPT = PROJECT_ROOT / "scripts" / "run_simulation.py"
SIMULATION_DEFAULT_DURATION_S = 600

DEFAULT_API_URL = "http://localhost:8000"
REQUEST_TIMEOUT_S = 5.0
SIMULATION_TIMEOUT_S = 900.0


# ── Helpers ──────────────────────────────────────────────────────────────────


def _safe_get(url: str, timeout: float = REQUEST_TIMEOUT_S) -> dict[str, Any] | None:
    """GET ``url`` and return JSON or ``None`` on any failure."""
    try:
        response = requests.get(url, timeout=timeout)
        response.raise_for_status()
        return response.json()
    except Exception as exc:  # noqa: BLE001
        logger.warning("GET {} failed: {}", url, exc)
        return None


def _safe_post(
    url: str, payload: dict[str, Any], timeout: float = REQUEST_TIMEOUT_S
) -> tuple[int | None, dict[str, Any] | None]:
    """POST ``payload`` to ``url`` and return (status, json) or (None, None)."""
    try:
        response = requests.post(url, json=payload, timeout=timeout)
        try:
            body = response.json()
        except ValueError:
            body = {"detail": response.text}
        return response.status_code, body
    except Exception as exc:  # noqa: BLE001
        logger.warning("POST {} failed: {}", url, exc)
        return None, None


def _discover_metrics_files() -> list[Path]:
    """Return any JSON metrics files under ``models/`` (recursive)."""
    if not MODELS_DIR.exists():
        return []
    return sorted(MODELS_DIR.rglob("*.json"))


def _discover_drift_reports() -> list[Path]:
    """Return any drift report files under ``reports/drift`` (HTML + JSON)."""
    if not DRIFT_DIR.exists():
        return []
    files = list(DRIFT_DIR.glob("*.html")) + list(DRIFT_DIR.glob("*.json"))
    return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)


def _load_json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to load JSON {}: {}", path, exc)
        return None


# ── Sidebar ──────────────────────────────────────────────────────────────────


def _sidebar() -> str:
    """Render shared sidebar controls and return the chosen API URL."""
    st.sidebar.title("tupletrouble-traffic")
    st.sidebar.caption("Sprint 3 — Monitoring dashboard")
    api_url = st.sidebar.text_input("API base URL", value=DEFAULT_API_URL)
    st.sidebar.markdown("---")
    st.sidebar.write("**Project root**")
    st.sidebar.code(str(PROJECT_ROOT))
    return api_url.rstrip("/")


# ── Tab 1: Live Predictions ─────────────────────────────────────────────────


def _tab_live_predictions(api_url: str) -> None:
    st.header("Live predictions")
    st.write(
        "Send a payload to ``/predict`` and accumulate predictions for a "
        "rolling visualisation. Use the sweep tool to fan out predictions "
        "across a range of inputs."
    )

    col1, col2 = st.columns(2)
    with col1:
        station_id = st.number_input("station_id", value=717045, step=1)
        speed = st.slider("speed (km/h)", min_value=0.0, max_value=120.0, value=55.0)
    with col2:
        flow = st.slider("flow (veh/5-min)", min_value=0.0, max_value=400.0, value=120.0)
        occupancy = st.slider("occupancy (0–1)", min_value=0.0, max_value=1.0, value=0.1)

    payload = {
        "station_id": int(station_id),
        "speed": float(speed),
        "flow": float(flow),
        "occupancy": float(occupancy),
    }

    if "prediction_history" not in st.session_state:
        st.session_state.prediction_history = []

    submit_col, sweep_col, clear_col = st.columns(3)
    with submit_col:
        submit = st.button("Send /predict", type="primary")
    with sweep_col:
        sweep = st.button("Sweep flow")
    with clear_col:
        if st.button("Clear history"):
            st.session_state.prediction_history = []

    if submit:
        status, body = _safe_post(f"{api_url}/predict", payload)
        _record_prediction(status, body, payload)

    if sweep:
        for f_val in range(50, 351, 50):
            sweep_payload = {**payload, "flow": float(f_val)}
            status, body = _safe_post(f"{api_url}/predict", sweep_payload)
            _record_prediction(status, body, sweep_payload)

    history = st.session_state.prediction_history
    if not history:
        st.info("No predictions yet. Submit a request above to populate the chart.")
        return

    df = pd.DataFrame(history)
    st.subheader("Prediction history")
    st.dataframe(df.tail(20), use_container_width=True)

    plot_df = df.dropna(subset=["predicted_flow"])
    if not plot_df.empty:
        fig = px.line(
            plot_df,
            x="ts",
            y="predicted_flow",
            color="congestion_level",
            markers=True,
            title="Predicted flow over time",
        )
        st.plotly_chart(fig, use_container_width=True)


def _record_prediction(
    status: int | None,
    body: dict[str, Any] | None,
    payload: dict[str, Any],
) -> None:
    """Append a row to the session-state prediction history."""
    entry = {
        "ts": datetime.now(UTC).isoformat(timespec="seconds"),
        "status": status,
        "station_id": payload.get("station_id"),
        "speed": payload.get("speed"),
        "flow": payload.get("flow"),
        "occupancy": payload.get("occupancy"),
        "predicted_flow": None,
        "congestion_level": None,
        "latency_ms": None,
        "model_version": None,
    }
    if status == 200 and isinstance(body, dict):
        entry.update(
            {
                "predicted_flow": body.get("predicted_flow"),
                "congestion_level": body.get("congestion_level"),
                "latency_ms": body.get("latency_ms"),
                "model_version": body.get("model_version"),
            }
        )
    elif status is None:
        st.error("Could not reach the API — check the URL in the sidebar.")
    elif status == 503:
        st.warning("API is degraded (503) — model not loaded.")
    else:
        st.warning(f"API returned {status}: {body}")
    st.session_state.prediction_history.append(entry)


# ── Tab 2: Model Comparison ─────────────────────────────────────────────────


def _tab_model_comparison() -> None:
    st.header("Model comparison")
    metrics_files = _discover_metrics_files()
    if not metrics_files:
        st.info(
            "No metrics JSON files found under ``models/`` yet. "
            "Training runs will write metrics here once Sprint 2 ML is merged."
        )
        return

    rows: list[dict[str, Any]] = []
    for path in metrics_files:
        data = _load_json(path)
        if data is None:
            continue
        rows.append(
            {
                "file": str(path.relative_to(PROJECT_ROOT)),
                "model": data.get("model") or data.get("name") or path.stem,
                "mae": data.get("mae"),
                "rmse": data.get("rmse"),
                "r2": data.get("r2"),
                "trained_at": data.get("trained_at") or data.get("timestamp"),
            }
        )

    if not rows:
        st.info("Metrics files found but none were parseable as JSON.")
        return

    df = pd.DataFrame(rows)
    st.dataframe(df, use_container_width=True)

    plot_df = df.dropna(subset=["rmse"])
    if not plot_df.empty:
        fig = px.bar(plot_df, x="model", y="rmse", title="RMSE by model (lower is better)")
        st.plotly_chart(fig, use_container_width=True)


# ── Tab 3: Drift Status ─────────────────────────────────────────────────────


def _tab_drift_status() -> None:
    st.header("Drift status")
    drift_files = _discover_drift_reports()
    if not drift_files:
        st.info(
            "No drift reports yet. Run ``python -m src.monitoring.drift`` "
            "(or trigger drift detection from your pipeline) to populate "
            "``reports/drift/``."
        )
        return

    latest = drift_files[0]
    st.caption(f"Latest report: ``{latest.relative_to(PROJECT_ROOT)}``")
    st.caption(f"Modified: {datetime.fromtimestamp(latest.stat().st_mtime, UTC).isoformat()}")

    if latest.suffix == ".json":
        data = _load_json(latest)
        if data is None:
            st.warning("Could not parse drift JSON.")
        else:
            st.json(data)
    elif latest.suffix == ".html":
        try:
            html = latest.read_text(encoding="utf-8")
            st.components.v1.html(html, height=800, scrolling=True)
        except Exception as exc:  # noqa: BLE001
            st.warning(f"Failed to render HTML drift report: {exc}")

    with st.expander("All drift reports"):
        for path in drift_files:
            st.write(f"- ``{path.relative_to(PROJECT_ROOT)}``")


# ── Tab 4: System Health ────────────────────────────────────────────────────


def _tab_system_health(api_url: str) -> None:
    st.header("System health")

    start = time.perf_counter()
    health = _safe_get(f"{api_url}/health")
    elapsed_ms = (time.perf_counter() - start) * 1000.0

    if health is None:
        st.error(f"Could not reach {api_url}/health — is the API running?")
        return

    status = health.get("status", "unknown")
    if status == "ok":
        st.success(f"API status: {status}")
    elif status == "degraded":
        st.warning(f"API status: {status} (model unavailable)")
    else:
        st.info(f"API status: {status}")

    cols = st.columns(3)
    cols[0].metric("Model version", health.get("model_version", "?"))
    cols[1].metric("Model source", health.get("model_source", "?"))
    cols[2].metric("/health latency (ms)", f"{elapsed_ms:.1f}")

    with st.expander("Raw /health payload"):
        st.json(health)

    drift_files = _discover_drift_reports()
    if drift_files:
        latest = drift_files[0]
        modified = datetime.fromtimestamp(latest.stat().st_mtime, UTC).isoformat()
        st.caption(f"Last drift snapshot: ``{latest.name}`` at {modified}")
    else:
        st.caption("No drift snapshot recorded yet.")


# ── Tab 4: Signal Control Demo (SUMO) ───────────────────────────────────────


_SIM_METRIC_LABELS: dict[str, str] = {
    "avg_queue_length": "Avg queue length (veh)",
    "total_delay_s": "Total delay (s)",
    "throughput_vehicles": "Throughput (veh)",
    "mean_speed_mps": "Mean speed (m/s)",
}


def _run_simulation_subprocess(api_url: str, duration_s: int) -> tuple[int, str, str]:
    """Invoke ``scripts/run_simulation.py`` and return (returncode, stdout, stderr)."""
    cmd = [
        sys.executable,
        str(SIMULATION_SCRIPT),
        "--duration",
        str(duration_s),
        "--api-url",
        api_url,
    ]
    logger.info("Launching simulation: {}", " ".join(cmd))
    try:
        proc = subprocess.run(  # noqa: S603
            cmd,
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=SIMULATION_TIMEOUT_S,
            check=False,
        )
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except subprocess.TimeoutExpired as exc:
        msg = f"Simulation timed out after {SIMULATION_TIMEOUT_S:.0f}s: {exc}"
        return 124, exc.stdout or "", msg
    except FileNotFoundError as exc:
        return 127, "", str(exc)
    except Exception as exc:  # noqa: BLE001
        return 1, "", f"Failed to launch simulation: {exc}"


def _build_comparison_frame(payload: dict[str, Any]) -> pd.DataFrame | None:
    """Convert a comparison.json payload into a baseline / predict-driven / delta frame."""
    baseline = payload.get("baseline") or {}
    predict_driven = payload.get("predict_driven") or {}
    delta_pct = payload.get("delta_pct") or {}
    if not baseline or not predict_driven:
        return None

    rows: list[dict[str, Any]] = []
    for key, label in _SIM_METRIC_LABELS.items():
        rows.append(
            {
                "Metric": label,
                "Baseline (fixed-time)": baseline.get(key),
                "Predict-driven": predict_driven.get(key),
                "Change (%)": delta_pct.get(key),
            }
        )
    return pd.DataFrame(rows)


_PHASE_LABELS = {
    0: "NS Green",
    1: "NS Yellow",
    2: "EW Green",
    3: "EW Yellow",
}


def _phase_text(snapshot_side: dict[str, Any]) -> str:
    """Render a short '<dir> <colour>' label from a snapshot's phase index."""
    phase = snapshot_side.get("phase")
    if phase is None:
        return "phase n/a"
    return _PHASE_LABELS.get(int(phase), f"Phase {phase}")


def _render_pane(
    placeholder: Any,
    base_fig: go.Figure,
    snapshot_side: dict[str, Any],
    *,
    key: str,
    policy_label: str,
    vehicles_override: list[dict[str, Any]] | None = None,
) -> None:
    """Clone the cached base figure, overlay vehicles + signals, render in-place."""
    fig = _sim_viz.clone_base(base_fig)
    vehicles = (
        vehicles_override if vehicles_override is not None else snapshot_side["vehicles"]
    )
    _sim_viz.draw_vehicles(fig, vehicles)
    _sim_viz.draw_signal(
        fig,
        snapshot_side["signal_state"],
        snapshot_side["controlled_lanes"],
        snapshot_side["stop_positions"],
    )
    _sim_viz.add_phase_badge(
        fig,
        policy_label=policy_label,
        phase_text=_phase_text(snapshot_side),
    )
    placeholder.plotly_chart(fig, use_container_width=True, key=key)


def _render_hud(
    holder: Any,
    *,
    step: int,
    duration_s: int,
    snap: dict[str, Any],
) -> None:
    """Live HUD strip with st.metric deltas for queue / throughput / decisions.

    Renders inside ``holder.container()`` so the entire row repaints atomically
    on each render — avoids the stale-cell flicker you get when overwriting
    individual metric placeholders.
    """
    baseline_q = int(snap["baseline"]["queue_total"])
    smart_q = int(snap["smart"]["queue_total"])
    queue_delta = smart_q - baseline_q  # negative = smart wins
    baseline_n = len(snap["baseline"]["vehicles"])
    smart_n = len(snap["smart"]["vehicles"])
    flow_delta = smart_n - baseline_n

    api_state = "API on" if snap["api_available"] else "API off (fixed-time fallback)"

    with holder.container():
        cols = st.columns(5)
        cols[0].metric(
            "Sim second",
            f"{step} / {duration_s}",
            help="Current TraCI step relative to total run length.",
        )
        cols[1].metric(
            "Baseline queue",
            f"{baseline_q} veh",
            help="Halted vehicles across all approaches on the fixed-time side.",
        )
        cols[2].metric(
            "Smart queue",
            f"{smart_q} veh",
            delta=f"{queue_delta:+d} veh",
            delta_color="inverse",
            help="Halted vehicles on the smart side. Negative delta = smart wins.",
        )
        cols[3].metric(
            "Smart throughput",
            f"{smart_n} on net",
            delta=f"{flow_delta:+d}",
            help="In-network vehicles right now on the smart side vs baseline.",
        )
        cols[4].metric(
            "Adaptive decisions",
            snap["decisions"],
            help=api_state,
        )

        saving_pct = snap["improvements"]["queue_pct"]
        st.progress(
            min(max((saving_pct + 50.0) / 100.0, 0.0), 1.0),
            text=f"Cumulative queue saving vs baseline: {saving_pct:+.1f}%  ·  {api_state}",
        )


_INTERP_FRAMES = 3  # intermediate frames rendered between two TraCI ticks


def _run_live_simulation(
    *,
    api_url: str,
    duration_s: int,
    policy: str,
    playback_speed: int,
) -> None:
    """Stream snapshots from :func:`iter_paired` and paint two Plotly panes."""
    policy_label = f"Smart: {policy}"
    baseline_label = "Fixed-time baseline"

    pane_l, pane_r = st.columns(2)
    with pane_l:
        st.markdown(f"**{baseline_label}**")
        left_holder = st.empty()
    with pane_r:
        st.markdown(f"**{policy_label}**")
        right_holder = st.empty()
    hud_holder = st.empty()
    spark_holder = st.empty()

    gen = iter_paired(
        duration_s=duration_s,
        api_url=api_url,
        policy=policy,
    )

    base_fig: go.Figure | None = None
    queue_history: list[dict[str, Any]] = []
    last_rendered = -1
    prev_snap: dict[str, Any] | None = None

    try:
        for snap in gen:
            step = snap["step"]

            if base_fig is None:
                # Build the cached background from whichever side first has
                # stop-line positions populated.
                stops = snap["smart"]["stop_positions"] or snap["baseline"]["stop_positions"]
                bounds = _sim_viz.derive_bounds(stops)
                base_fig = _sim_viz.base_intersection_figure(bounds)

            queue_history.append(
                {
                    "step": step,
                    "baseline": snap["baseline"]["queue_total"],
                    "smart": snap["smart"]["queue_total"],
                }
            )

            # Honour playback speed: only render every Nth step so the page
            # stays responsive (target ~10-15 FPS regardless of sim length).
            if (step - last_rendered) < playback_speed and step != duration_s:
                prev_snap = snap
                continue

            # Frame interpolation: render N intermediate frames between the
            # last rendered tick and this one so playback looks smooth instead
            # of stepping at 1 Hz.
            if prev_snap is not None and last_rendered >= 0 and _INTERP_FRAMES > 0:
                for i in range(1, _INTERP_FRAMES + 1):
                    alpha = i / (_INTERP_FRAMES + 1)
                    b_veh = _sim_viz.interpolate_vehicles(
                        prev_snap["baseline"]["vehicles"],
                        snap["baseline"]["vehicles"],
                        alpha,
                    )
                    s_veh = _sim_viz.interpolate_vehicles(
                        prev_snap["smart"]["vehicles"],
                        snap["smart"]["vehicles"],
                        alpha,
                    )
                    _render_pane(
                        left_holder,
                        base_fig,
                        snap["baseline"],
                        key=f"l_{step}_i{i}",
                        policy_label=baseline_label,
                        vehicles_override=b_veh,
                    )
                    _render_pane(
                        right_holder,
                        base_fig,
                        snap["smart"],
                        key=f"r_{step}_i{i}",
                        policy_label=policy_label,
                        vehicles_override=s_veh,
                    )

            last_rendered = step

            _render_pane(
                left_holder,
                base_fig,
                snap["baseline"],
                key=f"l_{step}",
                policy_label=baseline_label,
            )
            _render_pane(
                right_holder,
                base_fig,
                snap["smart"],
                key=f"r_{step}",
                policy_label=policy_label,
            )

            _render_hud(hud_holder, step=step, duration_s=duration_s, snap=snap)

            if len(queue_history) >= 2:
                spark_df = pd.DataFrame(queue_history)
                spark = px.line(
                    spark_df,
                    x="step",
                    y=["baseline", "smart"],
                    labels={"value": "queue (veh)", "step": "sim second"},
                    height=180,
                    color_discrete_map={
                        "baseline": "#9ca3af",
                        "smart": "#34c759",
                    },
                )
                spark.update_layout(
                    margin={"l": 30, "r": 10, "t": 10, "b": 30},
                    legend={"orientation": "h", "y": 1.1, "x": 0.0},
                    paper_bgcolor="#0e1117",
                    plot_bgcolor="#1c1c1c",
                    font={"color": "#f5f5f5"},
                )
                spark.update_xaxes(gridcolor="#262626")
                spark.update_yaxes(gridcolor="#262626")
                spark_holder.plotly_chart(
                    spark, use_container_width=True, key=f"spark_{step}"
                )

            prev_snap = snap
    except StopIteration:
        pass
    except Exception as exc:  # noqa: BLE001
        st.error(f"Live simulation aborted: {exc}")
        logger.exception("live sim error")
        return

    if last_rendered < 0:
        st.warning("No frames produced — check SUMO install and scenario builder.")


def _tab_signal_control(api_url: str) -> None:
    st.header("Signal Control")
    st.write(
        "Watch a fixed-time signal (left) and a smart adaptive signal (right) handle the "
        "*same* traffic demand on the *same* intersection. Both panes run inside this "
        "page — no external SUMO windows. Vehicles are speed-coloured arrows "
        "(red = stopped, green = free-flow) oriented along their heading; three-bulb "
        "traffic-light icons at each stop line show the live signal state. The smart "
        "side queries ``/predict`` every 15 sim-seconds and extends green for the "
        "busiest approach."
    )

    ctl_run, ctl_dur, ctl_pol, ctl_speed = st.columns([1, 1, 1, 1])
    with ctl_dur:
        duration_s = st.slider(
            "Duration (s)",
            min_value=60,
            max_value=600,
            value=120,
            step=30,
        )
    with ctl_pol:
        policy = st.selectbox(
            "Smart policy",
            options=["max-pressure", "proportional", "naive"],
            index=0,
        )
    with ctl_speed:
        speed_label = st.selectbox("Playback speed", options=["1×", "2×", "5×", "10×"], index=1)
        playback_speed = int(speed_label.rstrip("×"))
    with ctl_run:
        st.write("")
        st.write("")
        start_live = st.button("Start live simulation", type="primary", key="run_live_sim")

    if start_live:
        _run_live_simulation(
            api_url=api_url,
            duration_s=int(duration_s),
            policy=policy,
            playback_speed=playback_speed,
        )

    with st.expander("Legacy: static comparison run (subprocess-based fallback)"):
        st.caption(
            "Runs ``scripts/run_simulation.py`` to produce a one-shot comparison JSON "
            "and PNG. The live panes above are the headline; this is retained for "
            "deterministic reporting."
        )
        col_run_legacy, col_dur_legacy = st.columns([1, 1])
        with col_dur_legacy:
            legacy_duration_s = st.number_input(
                "Static run duration (s)",
                min_value=60,
                max_value=3600,
                value=SIMULATION_DEFAULT_DURATION_S,
                step=60,
                key="legacy_duration",
            )
        with col_run_legacy:
            st.write("")
            st.write("")
            run_legacy = st.button("Run static comparison", key="run_legacy_simulation")

        if run_legacy:
            if not SIMULATION_SCRIPT.exists():
                st.error("``scripts/run_simulation.py`` is not on disk yet.")
            else:
                with st.spinner(f"Running SUMO comparison against {api_url} ..."):
                    rc, stdout, stderr = _run_simulation_subprocess(
                        api_url, int(legacy_duration_s)
                    )
                if rc == 0:
                    st.success("Static run finished.")
                else:
                    st.error(f"Static run exited with code {rc}.")
                if stderr:
                    st.code(stderr)

        if SIMULATION_COMPARISON_PATH.exists():
            payload = _load_json(SIMULATION_COMPARISON_PATH)
            if payload is not None:
                frame = _build_comparison_frame(payload)
                if frame is not None:
                    st.dataframe(frame, use_container_width=True, hide_index=True)


# ── Entrypoint ──────────────────────────────────────────────────────────────


def main() -> None:
    st.set_page_config(
        page_title="tupletrouble-traffic monitoring",
        layout="wide",
    )
    api_url = _sidebar()
    tabs = st.tabs(
        [
            "Live Predictions",
            "Model Comparison",
            "Drift Status",
            "Signal Control",
            "System Health",
        ]
    )
    with tabs[0]:
        _tab_live_predictions(api_url)
    with tabs[1]:
        _tab_model_comparison()
    with tabs[2]:
        _tab_drift_status()
    with tabs[3]:
        _tab_signal_control(api_url)
    with tabs[4]:
        _tab_system_health(api_url)


if __name__ == "__main__":
    main()
