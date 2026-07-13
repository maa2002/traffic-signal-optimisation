# AI-Driven Traffic Signal Optimisation Platform

[![CI](https://github.com/maa2002/traffic-signal-optimisation/actions/workflows/ci.yml/badge.svg)](https://github.com/maa2002/traffic-signal-optimisation/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-2E86AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-2E86AB?style=flat-square)

An end-to-end ML system that forecasts urban traffic congestion 15 minutes ahead,
then evaluates adaptive traffic-signal control in a SUMO microsimulation.

> **Personal private copy.** This repository is maintained by **Muhammad Abdullah
> Aamir** as a record of his work on **Tuple Trouble**, a three-person project for
> UTS 42174 AI Studio (Autumn 2026). It preserves project attribution and credits
> **Marinto Richee James**, **Muhammad Abdullah Aamir**, and **Rithviknath Gali**.
> It does not claim sole authorship.

![Project hero](docs/img/project-hero.png)

## Muhammad Aamir's Contribution

My work focused on MLOps, infrastructure, and simulation/service integration:

- created the GitHub Actions CI scaffold, Makefile tooling, Ruff/pre-commit
  workflow, Docker build and health integration, and degraded-mode API check;
- built the multi-stage API image, development Compose stack, and production
  Compose configuration with health checks and restart/resource policies;
- implemented the Locust load-test harness and report template (TT-58);
- implemented scheduled drift snapshots and the monitoring operations runbook
  (TT-59);
- built the SUMO scenario generator and simulation extras (TT-67), then
  integrated per-approach pluggable policies and four-way comparison output
  (TT-71); and
- implemented the backend WebSocket simulation bridge, `/ws/sim` endpoint and
  CORS wiring, tests, and smoke client (TT-75).

Model development, adaptive-policy algorithms, the core FastAPI prediction
service, front ends, and final integration were collaborative or led by the
teammates credited below. The
[contribution record](docs/retrospective.md#individual-contributions) records
the detailed contribution breakdown.

## Overview

The Tuple Trouble team built a pipeline that turns traffic-sensor data into live
signal-control decisions. It uses PeMS traffic data to train congestion
forecasting models, serves predictions through a production-style API, and
compares adaptive control against fixed-time traffic lights in paired SUMO runs.

The system explores a practical question: can predicted traffic demand help
traffic lights react before queues build up?

## Verified Project Snapshot

- **15-minute forecasting:** XGBoost and LSTM models use speed, flow, occupancy,
  time-of-day, lag, and rolling-window features.
- **Adaptive signal control:** fixed-time and adaptive controllers run against
  identical demand in a synthetic four-way SUMO intersection.
- **Illustrative simulation result:** in one synthetic one-hour run (seed 42),
  the naive prediction-driven controller recorded a mean queue of 12.05 vehicles
  versus 13.16 for fixed-time control, an 8.4% reduction for that run.
- **Production-style delivery:** FastAPI serving, WebSocket simulation streaming,
  Docker packaging, drift monitoring, and GitHub Actions validation.
- **Verification:** 141 pytest cases were collected in July 2026; 139 passed and
  two environment-dependent cases were intentionally skipped.

> The reported XGBoost MAE of 29.17 comes from a generated 5,000-row time series
> with a chronological holdout. It is a synthetic pipeline benchmark, not a
> result on the real PeMS D7 dataset.
>
> Simulation percentages are prototype results, not measured real-world traffic
> impacts. The 8.4% value comes from one synthetic scenario and has not been
> validated across multiple seeds or with a significance test. Generated reports
> are not committed and should be regenerated before using the result elsewhere.
> Short demonstration runs may produce larger time-dependent dashboard proxies;
> those values are not evidence of prediction-model impact.

## Screenshots

### Live Prediction API

The UI calls the same FastAPI service used by the deployed backend. A user can
select a sensor station, adjust traffic inputs, and request a 15-minute-ahead
flow prediction with a congestion label.

![Live prediction](docs/img/live-prediction.png)

### Signal-Control Simulation

The simulation runs two intersections in lockstep: a fixed-time baseline and an
adaptive controller operating against the same synthetic demand. During a live
run, the adaptive side updates signal decisions and displays cumulative queue
and delay proxies alongside the fixed-time baseline.

## System Design

```text
PeMS traffic data
        |
        v
Feature engineering
  - time features
  - lag features
  - rolling statistics
        |
        v
Model training
  - XGBoost production model
  - LSTM comparison model
        |
        v
FastAPI service
  - /predict
  - /health
  - /metrics
  - /ws/sim
        |
        v
SUMO + TraCI simulation
        |
        v
Next.js live demo
```

## Tech Stack

| Area | Tools |
| --- | --- |
| Language | Python 3.11, TypeScript |
| Models | XGBoost, PyTorch LSTM |
| Data | pandas, NumPy, PeMS traffic sensor data |
| API | FastAPI, Uvicorn, Pydantic |
| Simulation | Eclipse SUMO, TraCI |
| Frontend | Next.js, React, deck.gl |
| Monitoring | Evidently AI, ClearML-compatible reporting |
| Deployment | Docker, Docker Compose, Railway-ready API image |
| Quality | pytest, Ruff, GitHub Actions |

## Key Capabilities

- Converts 5-minute traffic-sensor readings into model-ready features.
- Compares XGBoost and LSTM forecasting approaches.
- Serves live predictions with validation, health checks, and graceful degraded
  behaviour when a model is unavailable.
- Streams paired fixed-time and adaptive simulations over WebSockets.
- Includes max-pressure, proportional, predictive max-pressure, and
  self-organising traffic-light policies.
- Detects data drift across speed, flow, and occupancy distributions.
- Ships with Docker-based API deployment and Python/frontend CI gates.

See [`docs/`](docs/) for the API, monitoring, model, and simulation notes.

## API Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Service health and loaded-model metadata |
| `POST` | `/predict` | Predict 15-minute-ahead traffic flow |
| `GET` | `/metrics` | Model and service metrics |
| `GET` | `/openapi.json` | OpenAPI schema |
| `WS` | `/ws/sim` | Stream paired simulation frames |

## Run Locally

### Install the Python environment

```bash
pip install -e ".[dev]"
```

### Start the API

```bash
make serve
```

The API runs at `http://localhost:8000`.

### Run the web demo

```bash
cd web
npm ci
npm run dev
```

The web app runs at `http://localhost:3000`.

### Run verification

```bash
make lint
make format-check
make test
cd web && npm ci && npm run build
```

### Run with Docker

```bash
make docker-build
make docker-up
make docker-health
```

## Repository Layout

```text
src/            Data, models, training, serving, monitoring, and utilities
simulation/     SUMO scenarios and signal-control policies
web/            Next.js live demo
dashboards/     Streamlit dashboard and simulation visualisation
tests/          Unit, integration, API, simulation, and WebSocket tests
docs/           API, monitoring, model comparison, and simulation notes
docker/         Production API image and bundled baseline model
```

## Team and Attribution

| Contributor | Primary areas |
| --- | --- |
| Marinto Richee James | PeMS/data engineering, XGBoost and LSTM training, ClearML, adaptive-policy algorithms, and model hardening |
| Muhammad Abdullah Aamir | CI/tooling, Docker and production Compose, load testing, monitoring operations, SUMO integration, and backend WebSocket streaming |
| Rithviknath Gali | Core FastAPI/Pydantic service, Evidently integration, end-to-end testing, Streamlit/API documentation, and Sprint 3 coordination |

The repository's package metadata and copyright notice
intentionally continue to credit all three contributors.

## License

The collaborative project is licensed under the [MIT License](LICENSE);
copyright remains with all three contributors named there.
