"""Fetch the trained XGBoost model from ClearML at service startup.

Pulls the latest completed ``xgboost-real-pems`` task in the
``tupletrouble-traffic`` project, downloads the ``xgboost_baseline``
artifact (native UBJ binary produced by TT-30), and loads it into an
``xgboost.Booster`` instance ready for inference.  Never raises on
failure — returns ``None`` so the FastAPI app can start up and answer
``/health`` / ``/metrics`` even when ClearML credentials are missing
or the artifact isn't yet registered (CI, fresh checkouts).

Sprint 2 — TT-35.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from loguru import logger

from src.utils.config import (
    CLEARML_ARTIFACT_XGBOOST,
    CLEARML_PROJECT,
    CLEARML_TASK_XGBOOST_REAL,
)

if TYPE_CHECKING:
    import xgboost as xgb


@dataclass
class ModelBundle:
    """Loaded model + provenance.

    Attributes:
        booster: The ``xgboost.Booster`` ready for ``predict`` calls.
        version: Short identifier — ClearML task id prefix (8 chars) when
            loaded from ClearML, ``"local:<path>"`` when loaded from disk.
        source: Where the model came from (``"clearml"`` / ``"local"``).
        feature_names: Column names the booster was trained on (from
            ``booster.feature_names``); used by the feature builder to
            order columns correctly.
        metrics: Latest reported test-set metrics (MAE / RMSE / R²).
            Missing keys map to ``None``.
        task_name: ClearML task name the artifact was pulled from.
    """

    booster: xgb.Booster
    version: str
    source: str
    feature_names: list[str]
    metrics: dict[str, float | None]
    task_name: str | None = None


def _load_booster(artifact_path: Path) -> xgb.Booster:
    import xgboost as xgb

    booster = xgb.Booster()
    booster.load_model(str(artifact_path))
    return booster


def _metrics_from_task(task: object) -> dict[str, float | None]:
    """Read the last-iteration MAE / RMSE / R² from a ClearML task's scalars.

    Shape is permissive — if scalars are missing, the keys map to
    ``None`` and the API surfaces that cleanly via ``/metrics``.
    """
    result: dict[str, float | None] = {"mae": None, "rmse": None, "r2": None}
    try:
        scalars = task.get_reported_scalars()  # type: ignore[attr-defined]
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not read task scalars: {}", exc)
        return result

    test_metrics = scalars.get("Test Metrics") if isinstance(scalars, dict) else None
    if not test_metrics:
        return result

    for key, series_name in (("mae", "MAE"), ("rmse", "RMSE"), ("r2", "R2")):
        series = test_metrics.get(series_name) if isinstance(test_metrics, dict) else None
        if series and isinstance(series, dict):
            values = series.get("y") or []
            if values:
                try:
                    result[key] = float(values[-1])
                except (TypeError, ValueError):
                    pass
    return result


def load_from_clearml(
    project_name: str = CLEARML_PROJECT,
    task_name: str = CLEARML_TASK_XGBOOST_REAL,
    artifact_name: str = CLEARML_ARTIFACT_XGBOOST,
) -> ModelBundle | None:
    """Pull the latest trained booster + metrics from ClearML.

    Returns ``None`` on any failure (no creds, task not found, artifact
    missing, import error) — callers should treat that as "model
    unavailable" and surface a 503 from ``/predict``.
    """
    try:
        from clearml import Task
    except ImportError as exc:
        logger.error("clearml not installed ({}); cannot load model", exc)
        return None

    try:
        task = Task.get_task(project_name=project_name, task_name=task_name)
    except Exception as exc:  # noqa: BLE001
        logger.error(
            "ClearML task lookup failed (project='{}', task='{}'): {}",
            project_name,
            task_name,
            exc,
        )
        return None

    if task is None:
        logger.error(
            "No ClearML task named '{}' in project '{}' — train via TT-30 first",
            task_name,
            project_name,
        )
        return None

    try:
        artifacts = task.artifacts  # type: ignore[attr-defined]
    except Exception as exc:  # noqa: BLE001
        logger.error("Failed to access task.artifacts: {}", exc)
        return None

    if artifact_name not in artifacts:
        logger.error(
            "Artifact '{}' not present on task {}; available: {}",
            artifact_name,
            task.id,  # type: ignore[attr-defined]
            list(artifacts.keys()),
        )
        return None

    try:
        artifact_path = Path(artifacts[artifact_name].get_local_copy())
    except Exception as exc:  # noqa: BLE001
        logger.error("Artifact download failed: {}", exc)
        return None

    try:
        booster = _load_booster(artifact_path)
    except Exception as exc:  # noqa: BLE001
        logger.error("xgboost failed to load '{}': {}", artifact_path, exc)
        return None

    metrics = _metrics_from_task(task)
    feature_names = list(booster.feature_names or [])
    version = str(task.id)[:8]  # type: ignore[attr-defined]

    logger.info(
        "Loaded XGBoost model from ClearML task={} ({} features, version={})",
        task_name,
        len(feature_names),
        version,
    )
    return ModelBundle(
        booster=booster,
        version=version,
        source="clearml",
        feature_names=feature_names,
        metrics=metrics,
        task_name=task_name,
    )


def load_from_local(path: Path) -> ModelBundle | None:
    """Fall-back loader for a booster already on disk.

    Used in tests and for Docker images that bake the model in.  Metrics
    are unavailable via this path — the booster alone is enough for
    ``/predict`` but ``/metrics`` will report ``None`` values.
    """
    if not path.exists():
        logger.error("Local model file not found: {}", path)
        return None
    try:
        booster = _load_booster(path)
    except Exception as exc:  # noqa: BLE001
        logger.error("xgboost failed to load '{}': {}", path, exc)
        return None

    feature_names = list(booster.feature_names or [])
    return ModelBundle(
        booster=booster,
        version=f"local:{path.stem}",
        source="local",
        feature_names=feature_names,
        metrics={"mae": None, "rmse": None, "r2": None},
        task_name=None,
    )
