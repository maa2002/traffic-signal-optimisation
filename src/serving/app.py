"""FastAPI application for serving traffic prediction models.

Loads the trained XGBoost booster from ClearML at startup (Sprint 2,
TT-35) and serves real predictions via ``/predict``.  The model is
held in a small module-level state object so tests can swap in a fake
via ``override_model_bundle`` without spinning ClearML up in CI.

Sprint 1: placeholder endpoints scaffolded.
Sprint 2: real model loading + inference (TT-35).
"""

from __future__ import annotations

import asyncio
import os
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _pkg_version
from pathlib import Path

import numpy as np
import xgboost as xgb
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
from pydantic import BaseModel, Field

from src.serving.features import build_feature_row
from src.serving.model_loader import ModelBundle, load_from_clearml, load_from_local
from src.serving.sim_stream import stream_paired_sim
from src.utils.config import API_HOST, API_PORT

# CORS allow-list. Local dev origins are always included; production origins
# can be appended via the CORS_ORIGINS env var (comma-separated). The custom
# narrative front-end at web/ replaces the Streamlit dashboard and connects to
# both REST and /ws/sim from these origins.
_BASE_ORIGINS: tuple[str, ...] = (
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)
_EXTRA_ORIGINS = tuple(
    o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()
)
# Refuse to combine credentials with a wildcard — Starlette silently rejects
# every preflight in that mode and operators hit a dead end. Falling back to
# the dev allow-list is at least debuggable. (See bug-hunt P1 #10.)
if "*" in _EXTRA_ORIGINS:
    logger.warning(
        "CORS_ORIGINS contains '*' which is incompatible with allow_credentials=True; "
        "ignoring wildcard and using only the explicit origins.",
    )
    _EXTRA_ORIGINS = tuple(o for o in _EXTRA_ORIGINS if o != "*")
_ALLOWED_ORIGINS: tuple[str, ...] = _BASE_ORIGINS + _EXTRA_ORIGINS

# ── Pydantic models ────────────────────────────────────────────────────────────


class PredictionRequest(BaseModel):
    """Incoming payload for a single traffic prediction request.

    Attributes:
        station_id: PeMS detector station identifier.
        speed: Current observed speed in km/h.
        flow: Current observed flow in vehicles/5-min.
        occupancy: Current road occupancy (0.0–1.0).
        timestamp: Observation timestamp (ISO-8601).  Defaults to now.
    """

    station_id: int = Field(..., examples=[717045], description="PeMS station ID")
    speed: float = Field(..., ge=0.0, le=150.0, examples=[55.0], description="Speed km/h")
    flow: float = Field(..., ge=0.0, examples=[120.0], description="Flow veh/5-min")
    occupancy: float = Field(..., ge=0.0, le=1.0, examples=[0.1], description="Occupancy 0–1")
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="Observation time (UTC)",
    )


class PredictionResponse(BaseModel):
    """Response payload containing the congestion prediction.

    Attributes:
        station_id: Echo of the requested station.
        predicted_flow: Predicted traffic flow 15 min ahead.
        congestion_level: Categorical label — ``low``, ``medium``, or ``high``.
        model_version: Identifier of the model used for inference.
        model_source: Where the model was loaded from (``clearml`` / ``local``).
        latency_ms: Server-side prediction latency in milliseconds.
        timestamp: Time the prediction was generated (UTC).
    """

    station_id: int
    predicted_flow: float
    congestion_level: str
    model_version: str
    model_source: str
    latency_ms: float
    timestamp: datetime


# ── Model state (swappable for tests) ─────────────────────────────────────────


@dataclass
class _AppState:
    """Runtime-mutable state shared across request handlers."""

    bundle: ModelBundle | None = None
    load_errors: list[str] = field(default_factory=list)


_state = _AppState()


def override_model_bundle(bundle: ModelBundle | None) -> None:
    """Replace the loaded model — intended for pytest fixtures only."""
    _state.bundle = bundle
    _state.load_errors = [] if bundle is not None else ["overridden to None"]


def _classify_congestion(predicted_flow: float) -> str:
    """Map a predicted flow value to a coarse congestion label."""
    if predicted_flow > 200:
        return "high"
    if predicted_flow > 100:
        return "medium"
    return "low"


# ── Lifespan ──────────────────────────────────────────────────────────────────


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:  # noqa: ARG001
    """Load the model on startup. Try ClearML first; fall back to the bundled
    artefact at ``$MODEL_PATH/xgboost_baseline.ubj`` (baked into the Docker
    image so the service is self-contained on Railway / any host without
    ClearML creds). Final fallback is degraded mode."""
    logger.info("Startup: fetching XGBoost model from ClearML")
    # Both loaders do blocking HTTP / file I/O — bouncing to a thread keeps
    # the event loop responsive (uvicorn can accept connections during startup).
    bundle = await asyncio.to_thread(load_from_clearml)
    if bundle is None:
        local_path = Path(os.environ.get("MODEL_PATH", "/app/models")) / "xgboost_baseline.ubj"
        logger.info("ClearML unavailable — trying local artefact at {}", local_path)
        bundle = await asyncio.to_thread(load_from_local, local_path)
    if bundle is None:
        _state.bundle = None
        _state.load_errors.append("ClearML fetch returned None")
        _state.load_errors.append("local artefact not found")
        logger.warning(
            "Model unavailable at startup — /predict will return 503 until a model is loaded"
        )
    else:
        _state.bundle = bundle
        logger.info(
            "Model ready — version={} source={} features={}",
            bundle.version,
            bundle.source,
            len(bundle.feature_names),
        )
    yield
    logger.info("Shutdown")


try:
    _APP_VERSION = _pkg_version("tupletrouble-traffic")
except PackageNotFoundError:
    _APP_VERSION = "0.0.0+dev"

app = FastAPI(
    title="tupletrouble-traffic",
    description="AI-driven urban traffic congestion prediction API",
    version=_APP_VERSION,
    lifespan=_lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(_ALLOWED_ORIGINS),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def _log_requests(request: Request, call_next):  # type: ignore[no-untyped-def]
    """Log every incoming request and its response status."""
    logger.info("{} {}", request.method, request.url.path)
    response = await call_next(request)
    logger.info("→ {}", response.status_code)
    return response


# ── Endpoints ─────────────────────────────────────────────────────────────────


@app.get("/health", summary="Health check")
async def health() -> dict:
    """Return service health and loaded-model metadata."""
    bundle = _state.bundle
    if bundle is None:
        return {
            "status": "degraded",
            "model_version": "unavailable",
            "model_source": "none",
            "errors": _state.load_errors[-3:],
            "timestamp": datetime.now(UTC).isoformat(),
        }
    return {
        "status": "ok",
        "model_version": bundle.version,
        "model_source": bundle.source,
        "feature_count": len(bundle.feature_names),
        "timestamp": datetime.now(UTC).isoformat(),
    }


@app.post("/predict", response_model=PredictionResponse, summary="Predict congestion")
async def predict(request: PredictionRequest) -> PredictionResponse:
    """Return a traffic flow prediction 15 minutes ahead."""
    bundle = _state.bundle
    if bundle is None:
        logger.error("Prediction requested but no model is loaded")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Model not loaded — see /health for details",
        )

    start = time.perf_counter()
    features = build_feature_row(
        speed=request.speed,
        flow=request.flow,
        occupancy=request.occupancy,
        timestamp=request.timestamp,
        feature_names=bundle.feature_names or None,
    )

    def _predict_sync() -> float:
        # XGBoost's DMatrix + predict are CPU-bound C calls holding the GIL.
        # Running them inside an async handler blocks every other request on
        # the worker — including in-flight /ws/sim frames. Bounce to a thread
        # so the event loop keeps spinning.
        dmatrix = xgb.DMatrix(features.to_numpy(), feature_names=list(features.columns))
        prediction = bundle.booster.predict(dmatrix)
        return float(np.asarray(prediction).ravel()[0])

    predicted_flow = await asyncio.to_thread(_predict_sync)
    latency_ms = (time.perf_counter() - start) * 1000.0

    logger.debug(
        "station={} predicted_flow={:.3f} latency_ms={:.2f}",
        request.station_id,
        predicted_flow,
        latency_ms,
    )

    return PredictionResponse(
        station_id=request.station_id,
        predicted_flow=predicted_flow,
        congestion_level=_classify_congestion(predicted_flow),
        model_version=bundle.version,
        model_source=bundle.source,
        latency_ms=round(latency_ms, 3),
        timestamp=datetime.now(UTC),
    )


@app.get("/metrics", summary="Model performance metrics")
async def metrics() -> dict:
    """Return the loaded model's last-reported test-set metrics."""
    bundle = _state.bundle
    if bundle is None:
        return {
            "mae": None,
            "rmse": None,
            "r2": None,
            "model_version": "unavailable",
            "model_source": "none",
            "note": "No model loaded — see /health",
        }
    return {
        "mae": bundle.metrics.get("mae"),
        "rmse": bundle.metrics.get("rmse"),
        "r2": bundle.metrics.get("r2"),
        "model_version": bundle.version,
        "model_source": bundle.source,
        "task_name": bundle.task_name,
    }


# ── WebSocket: paired SUMO sim streaming (TT-75) ──────────────────────────────


@app.websocket("/ws/sim")
async def ws_sim(websocket: WebSocket) -> None:
    """Stream paired baseline/smart SUMO frames to the Next.js front-end.

    Protocol:

    1. Server accepts and sends ``{"type": "ready"}``.
    2. Client sends ``{"action": "start", "duration_s": int, "policy": str,
       "rush_hour": bool, "api_url": str}``.
    3. Server streams ``{"type": "frame", ...}`` per simulation step.
    4. Server sends ``{"type": "done", "total_steps": int}`` and closes.

    Any unexpected exception is translated to ``{"type": "error", ...}``
    before the socket is closed. One simulation per connection — no shared
    state across clients.
    """
    await websocket.accept()
    await websocket.send_json({"type": "ready"})
    total_steps = 0
    try:
        # Idle timeout: client must send {action: "start"} within 30 s of
        # receiving "ready" or the connection is closed. Otherwise an open
        # socket with no traffic is a trivial DoS vector.
        try:
            msg = await asyncio.wait_for(websocket.receive_json(), timeout=30.0)
        except TimeoutError:
            await websocket.close(code=1008, reason="start timeout (30s)")
            return
        if msg.get("action") != "start":
            await websocket.close(code=1008, reason="expected action=start")
            return
        # Coerce playback_rate carefully — `float("NaN")` is silently accepted
        # by Python but breaks pacing (NaN > 0 is False, disabling pacing
        # instead of running at 1x). Treat non-finite values as the default.
        raw_rate = msg.get("playback_rate", 1.0)
        try:
            playback_rate = float(raw_rate)
            if playback_rate != playback_rate or playback_rate in (
                float("inf"),
                float("-inf"),
            ):
                playback_rate = 1.0
        except (TypeError, ValueError):
            playback_rate = 1.0
        total_steps = await stream_paired_sim(
            websocket,
            duration_s=int(msg.get("duration_s", 180)),
            policy=str(msg.get("policy", "max-pressure")),
            rush_hour=bool(msg.get("rush_hour", True)),
            # API_HOST is "0.0.0.0" for binding but unreachable as a destination on
            # Windows — loop back through 127.0.0.1 for the colocated /predict.
            api_url=str(msg.get("api_url", f"http://127.0.0.1:{API_PORT}")),
            playback_rate=playback_rate,
        )
        await websocket.send_json({"type": "done", "total_steps": total_steps})
    except WebSocketDisconnect:
        logger.info("ws_sim: client disconnected after {} frames", total_steps)
    except Exception as exc:  # noqa: BLE001
        logger.exception("ws_sim: unhandled error")
        try:
            await websocket.send_json({"type": "error", "message": str(exc)})
        except RuntimeError:
            # Socket already closed — nothing else we can do.
            pass


if __name__ == "__main__":
    import uvicorn

    # uvicorn's "auto" WS resolver picks the legacy ``websockets_impl`` which
    # is broken against ``websockets>=14`` (legacy server API removed). Pin
    # the sansio impl so /ws/sim works out of the box.
    uvicorn.run(
        "src.serving.app:app",
        host=API_HOST,
        port=API_PORT,
        reload=True,
        ws="websockets-sansio",
    )
