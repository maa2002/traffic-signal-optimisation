"""Unit tests for the drift monitoring module.

Builds a synthetic PeMS-like reference dataset and a ``current`` dataset
with a 20% downward shift in mean speed.  Asserts that the detector flags
drift on ``speed`` but not on the unshifted columns.

Sprint 2 — TT-34.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.monitoring.drift import (
    DriftResult,
    FeatureDrift,
    detect_drift,
)
from src.utils.config import DRIFT_THRESHOLD

RNG_SEED = 42
N_ROWS = 1_000
REF_SPEED_MEAN = 60.0
REF_SPEED_STD = 8.0
REF_FLOW_MEAN = 140.0
REF_FLOW_STD = 30.0
REF_OCC_MEAN = 0.12
REF_OCC_STD = 0.04


def _synthetic_frame(
    n: int,
    speed_mean: float,
    *,
    seed: int,
    flow_mean: float = REF_FLOW_MEAN,
    occupancy_mean: float = REF_OCC_MEAN,
) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2025-01-01", periods=n, freq="5min")
    return pd.DataFrame(
        {
            "speed": rng.normal(speed_mean, REF_SPEED_STD, n).clip(0, 120),
            "flow": rng.normal(flow_mean, REF_FLOW_STD, n).clip(0, None),
            "occupancy": rng.normal(occupancy_mean, REF_OCC_STD, n).clip(0, 1),
        },
        index=idx,
    )


@pytest.fixture()
def reference() -> pd.DataFrame:
    return _synthetic_frame(N_ROWS, REF_SPEED_MEAN, seed=RNG_SEED)


@pytest.fixture()
def current_no_drift() -> pd.DataFrame:
    # same generating distribution, different RNG seed
    return _synthetic_frame(N_ROWS, REF_SPEED_MEAN, seed=RNG_SEED + 1)


@pytest.fixture()
def current_speed_drift() -> pd.DataFrame:
    # speed mean shifted down 20% per Sprint 2 brief
    shifted_mean = REF_SPEED_MEAN * 0.8
    return _synthetic_frame(N_ROWS, shifted_mean, seed=RNG_SEED + 2)


# ── shape / contract ──────────────────────────────────────────────────────────


class TestDetectDriftContract:
    def test_returns_drift_result(
        self, reference: pd.DataFrame, current_no_drift: pd.DataFrame
    ) -> None:
        result = detect_drift(reference, current_no_drift, generate_report=False)
        assert isinstance(result, DriftResult)

    def test_all_features_reported(
        self, reference: pd.DataFrame, current_no_drift: pd.DataFrame
    ) -> None:
        result = detect_drift(reference, current_no_drift, generate_report=False)
        assert set(result.per_feature.keys()) == {"speed", "flow", "occupancy"}

    def test_feature_drift_shape(
        self, reference: pd.DataFrame, current_no_drift: pd.DataFrame
    ) -> None:
        result = detect_drift(reference, current_no_drift, generate_report=False)
        for fd in result.per_feature.values():
            assert isinstance(fd, FeatureDrift)
            assert 0.0 <= fd.ks_statistic <= 1.0
            assert 0.0 <= fd.p_value <= 1.0
            assert fd.threshold == DRIFT_THRESHOLD

    def test_drift_share_matches_count(
        self, reference: pd.DataFrame, current_speed_drift: pd.DataFrame
    ) -> None:
        result = detect_drift(reference, current_speed_drift, generate_report=False)
        assert result.drift_share == len(result.drifted_features) / 3


# ── detection behaviour ──────────────────────────────────────────────────────


class TestDriftDetection:
    def test_no_drift_when_same_distribution(
        self, reference: pd.DataFrame, current_no_drift: pd.DataFrame
    ) -> None:
        result = detect_drift(reference, current_no_drift, generate_report=False)
        assert not result.any_drift
        assert result.drifted_features == []

    def test_speed_drift_detected_on_20pct_shift(
        self, reference: pd.DataFrame, current_speed_drift: pd.DataFrame
    ) -> None:
        result = detect_drift(reference, current_speed_drift, generate_report=False)
        assert "speed" in result.drifted_features
        assert result.per_feature["speed"].drift_detected
        assert result.per_feature["speed"].p_value < DRIFT_THRESHOLD

    def test_unshifted_features_not_drifted(
        self, reference: pd.DataFrame, current_speed_drift: pd.DataFrame
    ) -> None:
        # flow and occupancy share the reference distribution, so KS
        # should not flag them (with overwhelming probability for n=1000)
        result = detect_drift(reference, current_speed_drift, generate_report=False)
        assert not result.per_feature["flow"].drift_detected
        assert not result.per_feature["occupancy"].drift_detected

    def test_warning_emitted_on_drift(
        self,
        reference: pd.DataFrame,
        current_speed_drift: pd.DataFrame,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        from loguru import logger as loguru_logger

        handler_id = loguru_logger.add(caplog.handler, format="{message}", level="WARNING")
        try:
            detect_drift(reference, current_speed_drift, generate_report=False)
        finally:
            loguru_logger.remove(handler_id)
        assert any("Drift detected in 'speed'" in rec.message for rec in caplog.records)


# ── threshold configurability ────────────────────────────────────────────────


class TestThreshold:
    def test_strict_threshold_flags_more_features(
        self, reference: pd.DataFrame, current_speed_drift: pd.DataFrame
    ) -> None:
        strict = detect_drift(
            reference, current_speed_drift, threshold=0.5, generate_report=False
        )
        lax = detect_drift(
            reference, current_speed_drift, threshold=1e-10, generate_report=False
        )
        assert len(strict.drifted_features) >= len(lax.drifted_features)

    def test_threshold_propagated_to_feature_result(
        self, reference: pd.DataFrame, current_no_drift: pd.DataFrame
    ) -> None:
        custom = 0.01
        result = detect_drift(
            reference, current_no_drift, threshold=custom, generate_report=False
        )
        for fd in result.per_feature.values():
            assert fd.threshold == custom


# ── input validation ────────────────────────────────────────────────────────


class TestValidation:
    def test_missing_reference_column_raises(self, current_no_drift: pd.DataFrame) -> None:
        bad_reference = current_no_drift.drop(columns=["flow"])
        with pytest.raises(ValueError, match="Missing feature columns"):
            detect_drift(bad_reference, current_no_drift, generate_report=False)

    def test_missing_current_column_raises(self, reference: pd.DataFrame) -> None:
        bad_current = reference.drop(columns=["occupancy"])
        with pytest.raises(ValueError, match="Missing feature columns"):
            detect_drift(reference, bad_current, generate_report=False)

    def test_empty_reference_raises(self, current_no_drift: pd.DataFrame) -> None:
        empty_ref = current_no_drift.iloc[0:0]
        with pytest.raises(ValueError, match="non-empty"):
            detect_drift(empty_ref, current_no_drift, generate_report=False)


# ── report generation ────────────────────────────────────────────────────────


class TestReportGeneration:
    def test_html_report_written(
        self,
        reference: pd.DataFrame,
        current_speed_drift: pd.DataFrame,
        tmp_path: Path,
    ) -> None:
        result = detect_drift(
            reference,
            current_speed_drift,
            output_dir=tmp_path,
            report_filename="drift.html",
            generate_report=True,
        )
        # report_path is None when Evidently import fails in the test env;
        # skip the assertion in that case so CI without Evidently still runs
        if result.report_path is not None:
            assert result.report_path.exists()
            assert result.report_path.suffix == ".html"
            assert result.report_path.stat().st_size > 0

    def test_skip_report_when_disabled(
        self, reference: pd.DataFrame, current_no_drift: pd.DataFrame
    ) -> None:
        result = detect_drift(reference, current_no_drift, generate_report=False)
        assert result.report_path is None
