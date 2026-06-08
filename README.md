# AI-Driven Traffic Signal Optimisation Platform

![CI](https://github.com/Marinto-Richee/tupletrouble-traffic/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.11%2B-2E86AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-2E86AB?style=flat-square)

An end-to-end ML system that forecasts urban traffic congestion 15 minutes ahead,
then uses those predictions to drive adaptive traffic signal control in a SUMO
microsimulation.

![Project hero](docs/img/project-hero.png)

## Overview

This project turns traffic sensor data into live signal-control decisions. It
uses PeMS traffic data to train congestion forecasting models, serves predictions
through a production-style API, and compares adaptive signal control against
fixed-time traffic lights in a paired simulation.

The system is designed around a practical question: can predicted traffic demand
help traffic lights react before queues build up?

## Project Highlight

Developed a traffic congestion prediction system using **XGBoost and LSTM**
models to forecast vehicle flow 15 minutes ahead from PeMS sensor data.
Integrated predictions into an adaptive signal-control simulation, improving
queueing by up to **8.4% versus fixed-time traffic lights**, with supporting
MLOps infrastructure for API serving, Docker deployment, monitoring, and CI/CD.

## Results Snapshot

- **15-minute forecasting:** predicts future vehicle flow from speed, flow,
  occupancy, time-of-day, lag, and rolling-window features.
- **Adaptive signal control:** compares fixed-time lights against smart
  controllers in a SUMO four-way intersection simulation.
- **Traffic improvement:** final documented simulation showed up to **8.4% queue
  reduction** versus fixed-time control. Short live demo runs can show larger
  scenario-specific gains, such as **28.4% queue reduction** and **35.1% delay
  reduction** in a 180-second run.
- **Production-style delivery:** FastAPI serving, WebSocket simulation streaming,
  Docker packaging, drift monitoring, and CI/CD validation.
- **Reliability:** 118-test suite covering feature engineering, API behavior,
  model loading, monitoring, signal policies, simulation, and WebSocket flow.

## Screenshots

### Live Prediction API

The UI calls the same FastAPI service used by the deployed backend. A user can
select a sensor station, adjust traffic inputs, and get a 15-minute-ahead flow
prediction with a congestion label.

![Live prediction](docs/img/live-prediction.png)

### Signal-Control Simulation

The simulation runs two intersections in lockstep: a fixed-time baseline and an
adaptive controller using the model-backed signal policy.

![Smart signal simulation ready](docs/img/smart-signals-ready.png)

During a live run, the adaptive controller updates signal decisions and tracks
queue and delay reduction compared with the fixed-time baseline.

![Smart signal simulation running](docs/img/smart-signals-running.png)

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

- Converts 5-minute traffic sensor readings into model-ready features.
- Compares XGBoost and LSTM forecasting approaches.
- Serves live predictions with validation, health checks, and graceful degraded
  behavior when a model is unavailable.
- Streams paired fixed-time and adaptive signal-control simulations over
  WebSockets.
- Includes multiple adaptive policies, including max-pressure, proportional,
  predictive max-pressure, and self-organising traffic lights.
- Detects data drift across speed, flow, and occupancy distributions.
- Ships with Docker-based deployment and CI integration checks.

For the full technical breakdown, see the implementation notes in [`docs/`](docs/).

## API Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Service health and loaded-model metadata |
| `POST` | `/predict` | Predict 15-minute-ahead traffic flow |
| `GET` | `/metrics` | Model and service metrics |
| `GET` | `/openapi.json` | OpenAPI schema |
| `WS` | `/ws/sim` | Stream paired simulation frames |

## Run Locally

### Install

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
npm install
npm run dev
```

The web app runs at `http://localhost:3000`.

### Run tests

```bash
make test
```

### Run with Docker

```bash
make docker-build
make docker-up
make docker-health
```

## Repository Layout

```text
src/
  data/          Data loading and feature engineering
  models/        XGBoost and LSTM model code
  training/      Training entry points
  serving/       FastAPI app, model loading, WebSocket streaming
  monitoring/    Drift detection
simulation/      SUMO scenarios and signal-control policies
web/             Next.js live demo
tests/           Unit, integration, API, simulation, and WebSocket tests
docs/            API, monitoring, model comparison, and simulation notes
docker/          Production API image
```

## License

This project is licensed under the [MIT License](LICENSE).

