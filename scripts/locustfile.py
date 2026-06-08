"""Locust load test for the tupletrouble-traffic prediction API.

Targets the same endpoints CI exercises (`GET /health`, `POST /predict`)
with the canonical PeMS payload from ``tests/test_api.py``. Run via the
``loadtest`` Makefile target or directly:

    locust -f scripts/locustfile.py --headless -u 50 -r 5 -t 1m \
        --host http://localhost:8000

Sprint 3 — TT-58.
"""

from __future__ import annotations

import random

from locust import HttpUser, between, task

# Mirror VALID_PAYLOAD from tests/test_api.py so the load test exercises
# the same shape the integration tests already cover.
BASE_PAYLOAD: dict[str, float | int] = {
    "station_id": 717045,
    "speed": 55.0,
    "flow": 120.0,
    "occupancy": 0.1,
}


def _jittered_payload() -> dict[str, float | int]:
    """Return a copy of ``BASE_PAYLOAD`` with realistic numeric jitter."""
    return {
        "station_id": BASE_PAYLOAD["station_id"],
        "speed": round(random.uniform(20.0, 80.0), 2),
        "flow": round(random.uniform(40.0, 260.0), 2),
        "occupancy": round(random.uniform(0.02, 0.45), 3),
    }


class TrafficApiUser(HttpUser):
    """Simulated client hitting the API at human-ish cadence."""

    wait_time = between(0.5, 2.0)

    @task(8)
    def predict(self) -> None:
        with self.client.post(
            "/predict",
            json=_jittered_payload(),
            name="POST /predict",
            catch_response=True,
        ) as response:
            # 503 is the documented "model not loaded" path; treat as a
            # warning (degraded) rather than a hard error so the run
            # still produces a useful latency picture.
            if response.status_code == 200:
                response.success()
            elif response.status_code == 503:
                response.failure("503 degraded (model not loaded)")
            else:
                response.failure(f"unexpected status {response.status_code}")

    @task(2)
    def health(self) -> None:
        with self.client.get("/health", name="GET /health", catch_response=True) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"unexpected status {response.status_code}")
