# Monitoring — data drift detection

_Sprint 2 — TT-34. Owner: Rithviknath Gali._

Implemented in [src/monitoring/drift.py](../src/monitoring/drift.py).
Entry point: `src.monitoring.detect_drift(reference, current, ...)`.

## What we monitor

Three PeMS features drawn from every incoming prediction request /
production batch:

| Feature     | Role                        | Distribution (reference) |
| ----------- | --------------------------- | ------------------------ |
| `speed`     | km/h per 5-min interval     | quasi-Gaussian around the station mean |
| `flow`      | vehicles / 5-min            | heavy right tail (bursty) |
| `occupancy` | fraction of lane occupied   | bounded in `[0, 1]` |

These are the inputs the XGBoost baseline (Sprint 1) is most sensitive
to — covariate shift on any of them tends to degrade MAE faster than
shift on the derived temporal / lag features.

## Method

For each monitored feature we run a two-sample
**Kolmogorov–Smirnov test** (`scipy.stats.ks_2samp`,
`alternative="two-sided"`) between the reference window and the current
window. We flag drift when the resulting p-value is strictly below the
configured threshold.

| Knob                    | Default | Location |
| ----------------------- | ------- | -------- |
| Drift threshold (alpha) | `0.05`  | `DRIFT_THRESHOLD` in [src/utils/config.py](../src/utils/config.py) |
| Features monitored      | `speed, flow, occupancy` | `FEATURE_COLUMNS_RAW` |
| Reference dataset       | held-out slice of Sprint 1 training frame | passed explicitly to `detect_drift` |

Choice of `alpha = 0.05`: standard starting point that balances
sensitivity against false alarms for batches of ~1 000 rows (one station
×  ~3.5 days at 5-minute cadence). We can tighten to `0.01` once we
gather a baseline false-positive rate on stable production windows in
Sprint 3.

## Alerting

Each drifted feature emits a `loguru.warning` with the KS statistic,
p-value, and threshold. A final summary line reports how many of the
monitored features drifted, e.g.:

```
DRIFT ALERT — 1/3 features drifted: ['speed']
```

Downstream hooks (Slack, retraining trigger) plug into this log
channel; the aggregate is also returned as `DriftResult.any_drift` so
callers can branch on it programmatically.

## Visual report (Evidently AI)

Alongside the KS stats we generate an Evidently `DataDriftPreset` HTML
report (same KS statistic, same threshold) to give the team a visual
breakdown — distribution overlays, per-column drift badges — without
needing to run pandas interactively. The report is written to
`reports/drift/drift_report_<UTC-timestamp>.html`.

The HTML is uploaded to ClearML as an artifact on the drift-monitor
task, together with per-feature `ks_statistic` and `p_value` scalars and
an overall `drift_share` scalar. Project name is controlled by
`CLEARML_PROJECT` in [src/utils/config.py](../src/utils/config.py).

## Monitoring strategy

1. **Reference window** — frozen slice of Sprint 1 training data; refresh
   only after a validated retraining run.
2. **Current window** — rolling 24 h of `/predict` request features
   (Sprint 3 will wire the FastAPI request log into a DuckDB sink).
3. **Cadence** — run on a ClearML scheduler every 6 hours and also
   on-demand via `python -m src.monitoring.drift` (Sprint 3 scope).
4. **Response** — on `DRIFT ALERT`:
   - log + post to ClearML,
   - raise a Sprint 3 retraining trigger ticket if drift persists across
     two consecutive windows,
   - investigate with the Evidently HTML before retraining blindly.

## Tests

[tests/test_drift.py](../tests/test_drift.py) covers: contract
(`DriftResult` shape, all features reported), behaviour (no false
positive on same-distribution data, positive detection on 20 % downward
shift in `speed`, unshifted features stay clean), threshold
configurability, input validation (missing columns, empty frames), and
HTML report generation to a `tmp_path`. Run with `pytest tests/test_drift.py -v`.
