"""Central configuration for tupletrouble-traffic project.

All magic numbers, paths, and hyperparameters live here.
No hardcoded values anywhere else in the codebase.
"""
import os
from pathlib import Path

# Paths
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_RAW_DIR = PROJECT_ROOT / "data" / "raw"
DATA_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
MODELS_DIR = PROJECT_ROOT / "models"
REPORTS_DIR = PROJECT_ROOT / "reports"

# Aliases kept for backward compatibility within the project
DATA_RAW = DATA_RAW_DIR
DATA_PROCESSED = DATA_PROCESSED_DIR

# Data columns
TARGET_COLUMN = "flow"
FEATURE_COLUMNS_RAW = ["speed", "flow", "occupancy"]

# Temporal feature names (derived)
TEMPORAL_FEATURES = ["hour", "day_of_week", "month", "is_weekend", "is_rush_hour"]

# Feature engineering
LAG_STEPS = [1, 2, 3, 6, 12]
ROLLING_WINDOWS = [6, 12, 24]

# Train / test split
TEST_SIZE = 0.2
TRAIN_TEST_SPLIT = 1 - TEST_SIZE  # fraction to keep for training
VALIDATION_SPLIT = 0.1
RANDOM_STATE = 42

# Sequence config
SEQUENCE_LENGTH = 12  # 1 hour lookback (12 x 5-min intervals)
FORECAST_HORIZON = 3  # 15 min ahead (3 x 5-min intervals)

# Rush hour windows (inclusive start, exclusive end — hour-of-day integers)
RUSH_HOUR_MORNING = (7, 9)    # 07:00–09:00
RUSH_HOUR_EVENING = (16, 19)  # 16:00–19:00

# Model — XGBoost (Sprint 1)
XGBOOST_PARAMS = {
    "n_estimators": 200,
    "max_depth": 6,
    "learning_rate": 0.1,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "random_state": RANDOM_STATE,
}

# Model — LSTM (Sprint 2)
LSTM_PARAMS = {
    "hidden_size": 64,
    "num_layers": 2,
    "dropout": 0.2,
    "learning_rate": 0.001,
    "batch_size": 32,
    "epochs": 50,
}

# API
# Railway (and similar PaaS) injects PORT at container start. Honor it so the
# colocated SUMO simulator inside the API container can self-call /predict via
# 127.0.0.1:$PORT. Fall back to API_PORT for explicit local overrides, then
# 8000 for plain dev.
API_HOST = os.environ.get("API_HOST", "0.0.0.0")
API_PORT = int(os.environ.get("PORT") or os.environ.get("API_PORT") or "8000")

# ClearML experiment tracking
CLEARML_PROJECT = "tupletrouble-traffic"
CLEARML_TASK_XGBOOST = "xgboost-baseline"
CLEARML_TASK_XGBOOST_REAL = "xgboost-real-pems"
CLEARML_ARTIFACT_XGBOOST = "xgboost_baseline"
CLEARML_TASK_LSTM = "lstm-pems"

# Monitoring
DRIFT_THRESHOLD = 0.05
