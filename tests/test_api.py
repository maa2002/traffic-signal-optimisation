"""Tests for the FastAPI serving layer.

Uses FastAPI's TestClient (backed by httpx) for in-process integration tests.

Sprint 1: placeholder endpoint tests.
Sprint 2 (TT-35): real model wired in. A fake XGBoost booster is injected
via ``override_model_bundle`` so tests don't hit ClearML in CI. A separate
test class exercises the degraded path (no model loaded) to confirm the
/predict 503 and /health degraded signal.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.serving.app import app, override_model_bundle
from src.serving.model_loader import ModelBundle

VALID_PAYLOAD = {
    "station_id": 717045,
    "speed": 55.0,
    "flow": 120.0,
    "occupancy": 0.1,
}


def _fake_bundle() -> ModelBundle:
    """Train a cheap 5-tree XGBoost booster on synthetic data.

    Produces a real ``xgboost.Booster`` with the exact feature set the
    production pipeline emits, so end-to-end predict serialisation /
    DMatrix construction is exercised.
    """
    import xgboost as xgb

    from src.data.feature_engineering import engineer_features
    from src.utils.config import TARGET_COLUMN

    rng = np.random.default_rng(0)
    n = 500
    idx = pd.date_range("2025-01-01", periods=n, freq="5min")
    df = pd.DataFrame(
        {
            "speed": rng.normal(60, 8, n).clip(0, 120),
            "flow": rng.normal(140, 30, n).clip(0, None),
            "occupancy": rng.normal(0.12, 0.04, n).clip(0, 1),
        },
        index=idx,
    )
    engineered = engineer_features(df)
    x = engineered.drop(columns=[TARGET_COLUMN])
    y = engineered[TARGET_COLUMN]

    dtrain = xgb.DMatrix(x.to_numpy(), label=y.to_numpy(), feature_names=list(x.columns))
    booster = xgb.train({"objective": "reg:squarederror", "verbosity": 0}, dtrain, num_boost_round=5)
    return ModelBundle(
        booster=booster,
        version="test1234",
        source="local",
        feature_names=list(x.columns),
        metrics={"mae": 11.59, "rmse": 17.32, "r2": 0.9882},
        task_name="xgboost-real-pems",
    )


@pytest.fixture(scope="module")
def fake_bundle() -> ModelBundle:
    return _fake_bundle()


@pytest.fixture()
def client_with_model(fake_bundle: ModelBundle, monkeypatch: pytest.MonkeyPatch):
    # Short-circuit the lifespan ClearML fetch so CI / offline runs don't hit
    # the real ClearML server (and so test assertions can pin a known version).
    monkeypatch.setattr("src.serving.app.load_from_clearml", lambda: None)
    with TestClient(app) as client:
        override_model_bundle(fake_bundle)
        yield client
    override_model_bundle(None)


@pytest.fixture()
def client_without_model(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("src.serving.app.load_from_clearml", lambda: None)
    with TestClient(app) as client:
        override_model_bundle(None)
        yield client


# ── /health ───────────────────────────────────────────────────────────────────


class TestHealthEndpoint:
    def test_returns_200_when_model_loaded(self, client_with_model: TestClient) -> None:
        response = client_with_model.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"

    def test_reports_model_version_when_loaded(
        self, client_with_model: TestClient, fake_bundle: ModelBundle
    ) -> None:
        response = client_with_model.get("/health")
        assert response.json()["model_version"] == fake_bundle.version

    def test_reports_feature_count(self, client_with_model: TestClient) -> None:
        assert response_ok(client_with_model.get("/health"))["feature_count"] > 0

    def test_degraded_when_no_model(self, client_without_model: TestClient) -> None:
        payload = response_ok(client_without_model.get("/health"))
        assert payload["status"] == "degraded"
        assert payload["model_version"] == "unavailable"


# ── /predict (happy path, real booster) ──────────────────────────────────────


class TestPredictEndpoint:
    def test_valid_payload_returns_200(self, client_with_model: TestClient) -> None:
        response = client_with_model.post("/predict", json=VALID_PAYLOAD)
        assert response.status_code == 200

    def test_returns_real_prediction(
        self, client_with_model: TestClient, fake_bundle: ModelBundle
    ) -> None:
        payload = response_ok(client_with_model.post("/predict", json=VALID_PAYLOAD))
        # predicted_flow should be a finite float different from the input flow —
        # the booster is trained on noisy data so echoing is vanishingly unlikely
        assert isinstance(payload["predicted_flow"], float)
        assert np.isfinite(payload["predicted_flow"])
        assert payload["model_version"] == fake_bundle.version
        assert payload["model_source"] == "local"

    def test_congestion_classification(self, client_with_model: TestClient) -> None:
        payload = response_ok(client_with_model.post("/predict", json=VALID_PAYLOAD))
        assert payload["congestion_level"] in {"low", "medium", "high"}

    def test_response_echoes_station_id(self, client_with_model: TestClient) -> None:
        payload = response_ok(client_with_model.post("/predict", json=VALID_PAYLOAD))
        assert payload["station_id"] == VALID_PAYLOAD["station_id"]

    def test_latency_under_500ms(self, client_with_model: TestClient) -> None:
        # First call may JIT-warm pandas / xgboost; measure the second
        client_with_model.post("/predict", json=VALID_PAYLOAD)
        start = time.perf_counter()
        response = client_with_model.post("/predict", json=VALID_PAYLOAD)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        assert response.status_code == 200
        assert elapsed_ms < 500.0, f"request took {elapsed_ms:.1f} ms (DoD = 500ms)"
        # Server-side latency should be even tighter
        assert response.json()["latency_ms"] < 500.0

    def test_includes_latency_and_source_metadata(
        self, client_with_model: TestClient
    ) -> None:
        payload = response_ok(client_with_model.post("/predict", json=VALID_PAYLOAD))
        assert "latency_ms" in payload
        assert "model_source" in payload
        assert payload["latency_ms"] >= 0.0


# ── /predict (error paths) ───────────────────────────────────────────────────


class TestPredictValidation:
    def test_missing_required_field_returns_422(self, client_with_model: TestClient) -> None:
        bad = {k: v for k, v in VALID_PAYLOAD.items() if k != "flow"}
        assert client_with_model.post("/predict", json=bad).status_code == 422

    def test_speed_out_of_range_returns_422(self, client_with_model: TestClient) -> None:
        bad = {**VALID_PAYLOAD, "speed": -10.0}
        assert client_with_model.post("/predict", json=bad).status_code == 422

    def test_occupancy_out_of_range_returns_422(self, client_with_model: TestClient) -> None:
        bad = {**VALID_PAYLOAD, "occupancy": 1.5}
        assert client_with_model.post("/predict", json=bad).status_code == 422

    def test_empty_body_returns_422(self, client_with_model: TestClient) -> None:
        assert client_with_model.post("/predict", json={}).status_code == 422

    def test_503_when_model_not_loaded(self, client_without_model: TestClient) -> None:
        response = client_without_model.post("/predict", json=VALID_PAYLOAD)
        assert response.status_code == 503
        assert "Model not loaded" in response.json()["detail"]


# ── /metrics ─────────────────────────────────────────────────────────────────


class TestMetricsEndpoint:
    def test_returns_200(self, client_with_model: TestClient) -> None:
        assert client_with_model.get("/metrics").status_code == 200

    def test_returns_real_values_when_model_loaded(
        self, client_with_model: TestClient, fake_bundle: ModelBundle
    ) -> None:
        payload = response_ok(client_with_model.get("/metrics"))
        assert payload["mae"] == fake_bundle.metrics["mae"]
        assert payload["rmse"] == fake_bundle.metrics["rmse"]
        assert payload["r2"] == fake_bundle.metrics["r2"]
        assert payload["model_version"] == fake_bundle.version

    def test_none_values_when_model_unavailable(
        self, client_without_model: TestClient
    ) -> None:
        payload = response_ok(client_without_model.get("/metrics"))
        assert payload["mae"] is None
        assert payload["rmse"] is None
        assert payload["r2"] is None


# ── helpers ──────────────────────────────────────────────────────────────────


def response_ok(response) -> dict:
    assert response.status_code == 200, response.text
    return response.json()
