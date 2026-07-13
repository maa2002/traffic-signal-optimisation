# Project Retrospective and Contribution Record

This portfolio repository documents **Tuple Trouble**, a three-person project
for UTS 42174 AI Studio (Autumn 2026). It is maintained by Muhammad Abdullah
Aamir and preserves credit for Marinto Richee James and Rithviknath Gali. The
portfolio copy has a squashed Git history, so the contribution summary below is
the authoritative attribution record in this repository.

## Evidence boundaries

- The forecasting pipeline implements XGBoost and LSTM training for a
  15-minute horizon.
- The committed XGBoost metrics are from a generated 5,000-row time series, not
  a completed real PeMS D7 benchmark.
- The LSTM sweep runner is present, but full sweep results and the trained
  checkpoint are not committed.
- The reported 8.4% queue reduction is from one synthetic one-hour SUMO run
  using seed 42. It is not a real-world impact estimate or a multi-seed result.
- The current verification snapshot is 141 collected tests: 139 passed and two
  environment-dependent tests skipped.

## Individual contributions

| Contributor | Primary areas |
| --- | --- |
| Marinto Richee James | PeMS/data engineering, XGBoost and LSTM training, ClearML integration, adaptive-policy algorithms, and model hardening |
| Muhammad Abdullah Aamir | CI/tooling, Docker and production Compose, load testing, monitoring operations, SUMO integration, and backend WebSocket streaming |
| Rithviknath Gali | Core FastAPI/Pydantic service, Evidently integration, end-to-end testing, Streamlit/API documentation, and Sprint 3 coordination |

Muhammad Abdullah Aamir's documented work includes the CI scaffold and developer
tooling; Docker and production Compose configuration; the Locust harness and
monitoring runbook; the SUMO scenario and integration work in TT-67 and TT-71;
and the `/ws/sim` backend bridge, tests, and smoke client in TT-75.

## Lessons retained

- Keep chronological data splits and avoid shuffle-based leakage.
- Treat model, data, and generated-report availability as explicit evidence
  boundaries rather than implying that ignored artefacts are reproducible from
  the repository alone.
- Separate queue-driven and prediction-aware controllers when describing signal
  policy behaviour.
- Use CI, degraded-mode API behaviour, and small interfaces between simulation,
  serving, and UI components to make integration failures visible early.

The project remains collaborative work. This private portfolio copy highlights
Aamir's contribution without claiming sole authorship or rewriting the other
contributors' ownership.
