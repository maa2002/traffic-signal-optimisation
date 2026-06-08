# LSTM Hyperparameter Sweep — Plan & Results (TT-54)

Sweep script: [`scripts/sweep_lstm.py`](../scripts/sweep_lstm.py)
ClearML project: `tupletrouble-traffic/sprint3-lstm-sweep`
Dataset: PeMS District 7 5-minute station flow (falls back to PEMS04 / synthetic if D7 parquet missing — see `src/training/train.py::load_data`)
Sequence layout: `SEQUENCE_LENGTH=12` (1 h lookback), `FORECAST_HORIZON=3` (15 min ahead)
Split: chronological train 70 % / val 10 % / test 20 % (`shuffle=False`)

## Grid

| Axis           | Values                |
|----------------|-----------------------|
| `hidden_size`  | 32, 64, 128           |
| `num_layers`   | 1, 2                  |
| `dropout`      | 0.1, 0.3              |
| `learning_rate`| 1e-3, 5e-4            |

Full Cartesian = 24. We run 12 hand-picked trials that touch every level of every axis at least twice.

## Trials

| # | hidden | layers | dropout | lr     | Test MAE | Test RMSE | Test R² | ClearML task name                 | Notes |
|---|-------:|-------:|--------:|-------:|---------:|----------:|--------:|-----------------------------------|-------|
|  1|     32 |      1 |    0.10 | 1e-3   |    TBD   |    TBD    |   TBD   | `lstm-h32-l1-d0.10-lr1e-03`       |       |
|  2|     32 |      1 |    0.30 | 5e-4   |    TBD   |    TBD    |   TBD   | `lstm-h32-l1-d0.30-lr5e-04`       |       |
|  3|     32 |      2 |    0.10 | 5e-4   |    TBD   |    TBD    |   TBD   | `lstm-h32-l2-d0.10-lr5e-04`       |       |
|  4|     32 |      2 |    0.30 | 1e-3   |    TBD   |    TBD    |   TBD   | `lstm-h32-l2-d0.30-lr1e-03`       |       |
|  5|     64 |      1 |    0.10 | 5e-4   |    TBD   |    TBD    |   TBD   | `lstm-h64-l1-d0.10-lr5e-04`       |       |
|  6|     64 |      1 |    0.30 | 1e-3   |    TBD   |    TBD    |   TBD   | `lstm-h64-l1-d0.30-lr1e-03`       |       |
|  7|     64 |      2 |    0.10 | 1e-3   |    TBD   |    TBD    |   TBD   | `lstm-h64-l2-d0.10-lr1e-03`       | matches Sprint 2 baseline (dropout differs) |
|  8|     64 |      2 |    0.30 | 5e-4   |    TBD   |    TBD    |   TBD   | `lstm-h64-l2-d0.30-lr5e-04`       |       |
|  9|    128 |      1 |    0.10 | 1e-3   |    TBD   |    TBD    |   TBD   | `lstm-h128-l1-d0.10-lr1e-03`      |       |
| 10|    128 |      1 |    0.30 | 5e-4   |    TBD   |    TBD    |   TBD   | `lstm-h128-l1-d0.30-lr5e-04`      |       |
| 11|    128 |      2 |    0.10 | 5e-4   |    TBD   |    TBD    |   TBD   | `lstm-h128-l2-d0.10-lr5e-04`      | likely OOM-risk on 4 GB VRAM |
| 12|    128 |      2 |    0.30 | 1e-3   |    TBD   |    TBD    |   TBD   | `lstm-h128-l2-d0.30-lr1e-03`      | likely OOM-risk on 4 GB VRAM |

## How to run the full sweep

```bash
# Overnight run on real PeMS D7 data (drop sample CSV first if you want D7 priority).
# Default n-trials=12, epochs=50, batch_size=32 — pulled from src/utils/config.py.
python scripts/sweep_lstm.py
```

Smaller smoke check:

```bash
CLEARML_OFFLINE_MODE=1 python scripts/sweep_lstm.py --n-trials 2 --max-epochs 2
```

Results JSON is written to `reports/lstm_sweep_results.json`; each trial is also a standalone task in ClearML web UI under the sweep project for parallel-coordinates / comparison views.

## Smoke run (2026-05-14)

Local CPU smoke test on synthetic `pems_d7_sample.csv` (5 000 rows), `--n-trials 2 --max-epochs 2`:

| # | hidden | layers | dropout | lr   | Test MAE | Test RMSE | Test R²  |
|---|-------:|-------:|--------:|-----:|---------:|----------:|---------:|
| 1 |     32 |      1 |    0.10 | 1e-3 |  122.96  |  132.42   |  −6.24   |
| 2 |     32 |      1 |    0.30 | 5e-4 |  127.97  |  137.22   |  −6.78   |

These numbers are meaningless for ranking (2 epochs, synthetic data, untrained network). They only prove the pipeline end-to-end: data → features → sliding windows → LSTM → ClearML task → metrics JSON. Replace with the real D7 sweep once the parquet is downloaded.

## Selection criterion

After running the full sweep, pick the winning trial by **test MAE** (primary) with **test RMSE** as tiebreaker. If two trials are within 1 % MAE of each other, prefer the smaller model (fewer params → lower inference latency, easier to ship in the API container).
