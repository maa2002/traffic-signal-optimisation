"""Data drift detection for the tupletrouble-traffic pipeline.

Detects distribution shift between a reference dataset (training slice) and
a current production batch on the core PeMS features ``speed``, ``flow``,
and ``occupancy``.  Drift is flagged per-feature with a two-sample
Kolmogorov–Smirnov test and p-value threshold ``DRIFT_THRESHOLD``; an
Evidently HTML report is generated for visual inspection and (optionally)
uploaded to ClearML.

Sprint 2 — TT-34.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd
from loguru import logger
from scipy import stats

from src.utils.config import (
    CLEARML_PROJECT,
    DRIFT_THRESHOLD,
    FEATURE_COLUMNS_RAW,
    REPORTS_DIR,
)

if TYPE_CHECKING:
    pass

DEFAULT_FEATURES: tuple[str, ...] = tuple(FEATURE_COLUMNS_RAW)


@dataclass
class FeatureDrift:
    """Per-feature KS test result.

    Attributes:
        feature: Column name.
        ks_statistic: Two-sample KS statistic (0 = identical, 1 = disjoint).
        p_value: Two-sided p-value for the null 'same distribution'.
        drift_detected: ``True`` when ``p_value < threshold``.
        threshold: Alpha used for the decision.
    """

    feature: str
    ks_statistic: float
    p_value: float
    drift_detected: bool
    threshold: float


@dataclass
class DriftResult:
    """Aggregate drift outcome for a reference/current comparison."""

    per_feature: dict[str, FeatureDrift]
    drifted_features: list[str]
    drift_share: float
    report_path: Path | None
    threshold: float
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))

    @property
    def any_drift(self) -> bool:
        return len(self.drifted_features) > 0


def _validate_frames(
    reference: pd.DataFrame,
    current: pd.DataFrame,
    features: tuple[str, ...],
) -> None:
    missing_ref = [c for c in features if c not in reference.columns]
    missing_cur = [c for c in features if c not in current.columns]
    if missing_ref or missing_cur:
        raise ValueError(
            f"Missing feature columns — reference={missing_ref}, current={missing_cur}"
        )
    if reference.empty or current.empty:
        raise ValueError("Reference and current frames must both be non-empty")


def _ks_per_feature(
    reference: pd.DataFrame,
    current: pd.DataFrame,
    features: tuple[str, ...],
    threshold: float,
) -> dict[str, FeatureDrift]:
    results: dict[str, FeatureDrift] = {}
    for col in features:
        ref_vals = reference[col].dropna().to_numpy()
        cur_vals = current[col].dropna().to_numpy()
        ks = stats.ks_2samp(ref_vals, cur_vals, alternative="two-sided", mode="auto")
        drifted = bool(ks.pvalue < threshold)
        results[col] = FeatureDrift(
            feature=col,
            ks_statistic=float(ks.statistic),
            p_value=float(ks.pvalue),
            drift_detected=drifted,
            threshold=threshold,
        )
    return results


def _generate_evidently_report(
    reference: pd.DataFrame,
    current: pd.DataFrame,
    report_path: Path,
    threshold: float,
) -> Path | None:
    """Write an Evidently HTML drift report.

    Returns the report path on success, ``None`` if Evidently is unavailable
    or report generation fails — the KS results are still returned so drift
    detection keeps working in environments without Evidently.
    """
    try:
        from evidently.legacy.metric_preset import DataDriftPreset
        from evidently.legacy.report import Report
    except ImportError as exc:
        logger.error("Evidently unavailable ({}); skipping HTML report", exc)
        return None

    try:
        report = Report(
            metrics=[DataDriftPreset(stattest="ks", stattest_threshold=threshold)]
        )
        report.run(reference_data=reference, current_data=current)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report.save_html(str(report_path))
        logger.info("Evidently drift report written: {}", report_path)
        return report_path
    except Exception as exc:  # noqa: BLE001 — keep pipeline alive on report failure
        logger.error("Evidently report failed: {}", exc)
        return None


def _upload_to_clearml(result: DriftResult, project_name: str) -> None:
    """Upload the HTML report and per-feature KS scalars to ClearML."""
    try:
        from clearml import Task
    except ImportError as exc:
        logger.error("clearml not installed ({}); skipping ClearML upload", exc)
        return

    try:
        task_name = f"drift-{result.timestamp.strftime('%Y%m%d-%H%M%S')}"
        task = Task.init(
            project_name=project_name,
            task_name=task_name,
            task_type=Task.TaskTypes.monitor,
            reuse_last_task_id=False,
            auto_connect_frameworks=False,
        )
        logger_cml = task.get_logger()
        for col, fd in result.per_feature.items():
            logger_cml.report_scalar(
                title="drift/ks_statistic",
                series=col,
                value=fd.ks_statistic,
                iteration=0,
            )
            logger_cml.report_scalar(
                title="drift/p_value",
                series=col,
                value=fd.p_value,
                iteration=0,
            )
        logger_cml.report_scalar(
            title="drift/share", series="overall", value=result.drift_share, iteration=0
        )
        task.set_parameter("drift/threshold", result.threshold)
        task.set_parameter("drift/drifted_features", ",".join(result.drifted_features))
        if result.report_path is not None and result.report_path.exists():
            task.upload_artifact(
                name="evidently_drift_report",
                artifact_object=str(result.report_path),
            )
        task.close()
        logger.info("Drift results uploaded to ClearML task '{}'", task_name)
    except Exception as exc:  # noqa: BLE001 — ClearML is optional in tests/CI
        logger.error("ClearML upload failed: {}", exc)


def detect_drift(
    reference: pd.DataFrame,
    current: pd.DataFrame,
    *,
    features: tuple[str, ...] = DEFAULT_FEATURES,
    threshold: float = DRIFT_THRESHOLD,
    output_dir: Path | None = None,
    report_filename: str | None = None,
    generate_report: bool = True,
    log_to_clearml: bool = False,
    clearml_project: str = CLEARML_PROJECT,
) -> DriftResult:
    """Detect feature drift between reference and current datasets.

    Args:
        reference: Training-time / baseline DataFrame.
        current: Production / batch-under-test DataFrame.
        features: Columns to compare (default: speed, flow, occupancy).
        threshold: KS p-value threshold — drift flagged when ``p < threshold``.
        output_dir: Directory for HTML reports; defaults to ``reports/drift``.
        report_filename: Override report filename (timestamped by default).
        generate_report: Whether to write the Evidently HTML report.
        log_to_clearml: Whether to push the report + scalars to ClearML.
        clearml_project: ClearML project name for the monitor task.

    Returns:
        ``DriftResult`` with per-feature KS stats and drifted feature list.
        Emits a ``loguru.warning`` for each drifted feature and a summary
        warning when any drift is detected.
    """
    _validate_frames(reference, current, features)

    per_feature = _ks_per_feature(reference, current, features, threshold)
    drifted = [name for name, fd in per_feature.items() if fd.drift_detected]
    drift_share = len(drifted) / len(features)

    for name in drifted:
        fd = per_feature[name]
        logger.warning(
            "Drift detected in '{}': KS={:.4f}, p={:.4g} < {} ",
            name,
            fd.ks_statistic,
            fd.p_value,
            threshold,
        )

    report_path: Path | None = None
    if generate_report:
        out = output_dir or (REPORTS_DIR / "drift")
        filename = report_filename or (
            f"drift_report_{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.html"
        )
        report_path = _generate_evidently_report(
            reference[list(features)], current[list(features)], out / filename, threshold
        )

    result = DriftResult(
        per_feature=per_feature,
        drifted_features=drifted,
        drift_share=drift_share,
        report_path=report_path,
        threshold=threshold,
    )

    if result.any_drift:
        logger.warning(
            "DRIFT ALERT — {}/{} features drifted: {}",
            len(drifted),
            len(features),
            drifted,
        )
    else:
        logger.info("No drift across {} features (threshold={})", len(features), threshold)

    if log_to_clearml:
        _upload_to_clearml(result, project_name=clearml_project)

    return result
