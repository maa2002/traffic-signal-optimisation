"""XGBoost model for traffic congestion prediction.

Gradient-boosted tree model trained on engineered PeMS features.
Wraps xgboost.XGBRegressor with a consistent train/evaluate interface.

Sprint 1 implementation.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from loguru import logger
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from xgboost import XGBRegressor

from src.utils.config import XGBOOST_PARAMS


class XGBoostTrafficModel:
    """Wrapper around XGBRegressor for traffic flow prediction.

    Attributes:
        params: XGBoost hyperparameters used to construct the model.
        model: Underlying ``XGBRegressor`` instance (``None`` until trained).
    """

    def __init__(self, params: dict | None = None) -> None:
        """Initialise the model with optional hyperparameter overrides.

        Args:
            params: Dict of XGBoost hyperparameters.  Defaults to
                ``config.XGBOOST_PARAMS`` when ``None``.
        """
        self.params: dict = params if params is not None else dict(XGBOOST_PARAMS)
        self.model: XGBRegressor | None = None
        logger.debug("XGBoostTrafficModel initialised with params: {}", self.params)

    def train(self, x_train: pd.DataFrame, y_train: pd.Series) -> None:
        """Fit the XGBoost model on training data.

        Args:
            x_train: Feature matrix (n_samples × n_features).
            y_train: Target series (traffic flow values).
        """
        logger.info(
            "Training XGBoost on {} samples, {} features",
            len(x_train),
            x_train.shape[1],
        )
        self.model = XGBRegressor(**self.params)
        self.model.fit(x_train, y_train)
        logger.info("XGBoost training complete")

    def predict(self, x: pd.DataFrame) -> np.ndarray:
        """Generate predictions for the given feature matrix.

        Args:
            x: Feature matrix with the same columns used during training.

        Returns:
            1-D NumPy array of predicted traffic flow values.

        Raises:
            RuntimeError: If the model has not been trained yet.
        """
        if self.model is None:
            raise RuntimeError("Model must be trained before calling predict()")
        return self.model.predict(x)

    def evaluate(self, x_test: pd.DataFrame, y_test: pd.Series) -> dict[str, float]:
        """Evaluate the model on a held-out test set.

        Args:
            x_test: Feature matrix for the test split.
            y_test: Ground-truth target values.

        Returns:
            Dict with keys ``"mae"``, ``"rmse"``, and ``"r2"``.

        Raises:
            RuntimeError: If the model has not been trained yet.
        """
        y_pred = self.predict(x_test)
        mae = float(mean_absolute_error(y_test, y_pred))
        rmse = float(np.sqrt(mean_squared_error(y_test, y_pred)))
        r2 = float(r2_score(y_test, y_pred))
        metrics = {"mae": mae, "rmse": rmse, "r2": r2}
        logger.info("Evaluation — MAE: {:.4f}  RMSE: {:.4f}  R²: {:.4f}", mae, rmse, r2)
        return metrics

    def get_feature_importance(self) -> dict[str, float]:
        """Return feature importance scores from the trained model.

        Returns:
            Dict mapping feature name → importance score (gain-based).

        Raises:
            RuntimeError: If the model has not been trained yet.
        """
        if self.model is None:
            raise RuntimeError("Model must be trained before calling get_feature_importance()")
        scores = self.model.get_booster().get_score(importance_type="gain")
        # Sort descending by importance
        return dict(sorted(scores.items(), key=lambda kv: kv[1], reverse=True))
