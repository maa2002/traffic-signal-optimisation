# Monitoring runbook

_Sprint 3 — TT-59. Owner: Muhammad Abdullah Aamir._

Companion to [docs/monitoring.md](monitoring.md) (Sprint 2 — TT-34, the
drift-detection implementation). This runbook covers **operational**
concerns: scheduled snapshots, alerting thresholds, and the response
sequence when something fires.

## Scheduled snapshots

Entry point: [`scripts/run_drift_snapshot.py`](../scripts/run_drift_snapshot.py).

```bash
python scripts/run_drift_snapshot.py \
    --reference data/raw/pems_d7_reference.csv \
    --current  data/raw/pems_d7_current.csv \
    --clearml
```

Cron / docker-schedule snippet — run every 6 h:

```cron
0 */6 * * * /usr/bin/python /app/scripts/run_drift_snapshot.py \
    --reference /app/data/raw/pems_d7_reference.csv \
    --current  /app/data/latest/current.csv \
    --clearml
```

Exit codes:

| Code | Meaning | On-call action |
|---|---|---|
| `0` | No drift | None |
| `2` | `drift_share` in `(0.5, 0.7]` — **warn** | Open a ticket, inspect the HTML report, do not page |
| `3` | `drift_share > 0.7` — **page** | Page on-call ML lead, follow the response sequence below |
| `1` | Snapshot failed to run | Page on-call MLOps, investigate inputs/credentials |

## Alerting thresholds

| Signal | Warn | Page |
|---|---|---|
| `drift_share` (fraction of monitored features drifted) | `> 0.5` | `> 0.7` |
| Snapshot freshness (`now - last_snapshot`) | — | `> 24 h` |
| Snapshot exit code | `2` | `1`, `3` |
| `/health` `status` | `degraded` for > 15 min | `degraded` for > 60 min |
| `/predict` 503 rate (rolling 5 min) | `> 1%` | `> 5%` |

Snapshot freshness is enforced by an external watchdog (cron sentinel or
ClearML schedule monitor) — the snapshot script itself can't detect that
it failed to run. The simplest watchdog: a second cron that fires if the
newest file in `reports/drift/` is older than 24 hours.

## Response sequence on a page

1. **Confirm** — pull the latest Evidently HTML from `reports/drift/` (or
   ClearML artifact `evidently_drift_report` on the most recent
   `drift-*` task). Verify which features drifted and how badly (KS
   statistic + distribution plot).
2. **Triage** — distinguish:
   - **Sensor outage** (e.g. `flow` flatlines): contact data team, do
     not retrain on bad data. Roll back the `current` window if needed.
   - **True covariate shift** (e.g. seasonal pattern, road works): file
     a Sprint 3 retraining trigger ticket; do not block production.
   - **Schema break** (missing column, type mismatch): the script raises
     `ValueError` and exits `1`; this is the MLOps on-call's problem.
3. **Mitigate** — if `/predict` error rate is also elevated, the model
   is producing nonsense on the shifted input. Options:
   - Failover to the last-known-good model bundle via `MODEL_REGISTRY_URI`.
   - Roll back the API container (compose `restart: unless-stopped` will
     keep it up; use `docker compose pull` + `up -d` after pinning to a
     previous image tag).
4. **Communicate** — update the team Slack channel with the drift
   summary, planned action, and rollback ETA.

## Container hygiene

All long-running containers in [`docker-compose.prod.yml`](../docker-compose.prod.yml)
have `restart: unless-stopped`. There is no separate monitoring
container today — drift snapshots run as scheduled jobs on the host (or
inside a sidecar via `docker compose run --rm api python
scripts/run_drift_snapshot.py ...`). If a long-running monitoring
service is added in future, mirror the api service's `restart` policy
and healthcheck shape.

## See also

- [docs/monitoring.md](monitoring.md) — drift detection method and rationale
- [src/monitoring/drift.py](../src/monitoring/drift.py) — implementation
- [docs/load_test_report.md](load_test_report.md) — load testing harness
