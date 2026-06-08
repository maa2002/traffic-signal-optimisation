# Load test report — `tupletrouble-traffic` API

_Sprint 3 — TT-58. Owner: Muhammad Abdullah Aamir._

Locust harness at [`scripts/locustfile.py`](../scripts/locustfile.py). Run via:

```bash
pip install -e '.[loadtest]'
make loadtest
# equivalent: locust -f scripts/locustfile.py --headless -u 50 -r 5 -t 1m \
#            --host http://localhost:8000
```

## Scenario

| Knob | Value | Rationale |
|---|---|---|
| Users (concurrency) | `50` | 10x the expected steady-state of one client team |
| Spawn rate | `5 users/s` | Smooth ramp so cold-start latency is visible |
| Duration | `1 min` | DoD smoke; ramp up to `--run-time 10m` for soak tests |
| Endpoints | `POST /predict` (80%), `GET /health` (20%) | Mirrors real traffic ratio |
| Payload | Jittered `VALID_PAYLOAD` from `tests/test_api.py` | Same shape CI exercises |

## Acceptance thresholds

| Metric | Target | Source |
|---|---|---|
| p95 latency `/predict` | < 500 ms | `tests/test_api.py::test_latency_under_500ms` |
| Error rate | < 1% (excluding documented 503 degraded) | Sprint DoD |
| Throughput | >= 50 req/s sustained on a 2-CPU container | Sprint DoD (matches compose resource limits) |

## Results — TBD

Run against `docker-compose.prod.yml` on a dev workstation; fill in after
the first execution. Re-run on every release candidate.

| Run | Date (UTC) | Build SHA | Throughput (RPS) | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | Notes |
|---|---|---|---|---|---|---|---|---|
| 1 | TBD | TBD | TBD | TBD | TBD | TBD | TBD | TBD |
| 2 | TBD | TBD | TBD | TBD | TBD | TBD | TBD | TBD |

## How to capture numbers

1. Bring up the production stack: `docker compose -f docker-compose.prod.yml up -d`
2. Wait for `/health` to report `status=ok` (model loaded).
3. Run `make loadtest`. Locust prints aggregate stats on exit.
4. Copy the `Aggregated` row's `Requests/s`, p50/p95/p99, and failure rate
   into the table above.
5. Commit the updated row with the build SHA in the message.

## Failure modes worth watching

- **503 spike** — model bundle failed to load; check `MODEL_REGISTRY_URI` and
  ClearML creds. The locustfile reports 503 as a `failure` so the rate will
  be visible in the Locust summary.
- **Latency cliff at >100 RPS** — usually XGBoost DMatrix construction on
  the hot path. Re-run with `--users 100 --spawn-rate 10` to confirm and
  open a perf ticket.
- **OOMKilled** — compose limits memory to 2 GiB; if the container is
  killed under load, bump `deploy.resources.limits.memory` in
  `docker-compose.prod.yml` and re-test.
