.PHONY: setup train serve test lint lint-fix format format-check clean docker-build docker-up docker-down docker-logs docker-health dashboard docs-api loadtest simulate simulate-all

VENV := .venv
# Cross-platform venv layout: POSIX (.venv/bin) vs Windows (.venv/Scripts).
ifeq ($(OS),Windows_NT)
VENV_BIN := $(VENV)/Scripts
EXE := .exe
else
VENV_BIN := $(VENV)/bin
EXE :=
endif
PYTHON := $(VENV_BIN)/python$(EXE)
PIP := $(VENV_BIN)/pip$(EXE)
PYTHON_PATHS := src/ tests/ simulation/ dashboards/ scripts/

## setup: Create venv, install all deps, init pre-commit and DVC
setup:
	python -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -e ".[dev]"
	$(VENV_BIN)/pre-commit install
	$(VENV_BIN)/dvc init --no-scm 2>/dev/null || true
	@echo "Setup complete. Activate with: source $(VENV_BIN)/activate"

## train: Run the model training pipeline
train:
	$(PYTHON) -m src.training.train

## serve: Start the FastAPI prediction server (hot-reload)
serve:
	$(VENV_BIN)/uvicorn src.serving.app:app --reload --host 0.0.0.0 --port 8000

## test: Run the full test suite with coverage
test:
	$(VENV_BIN)/pytest tests/ -v --tb=short --cov=src --cov-report=term-missing

## lint: Check source code with ruff
lint:
	$(VENV_BIN)/ruff check $(PYTHON_PATHS)

## lint-fix: Auto-fix ruff lint errors
lint-fix:
	$(VENV_BIN)/ruff check --fix $(PYTHON_PATHS)

## format: Auto-format source code with ruff
format:
	$(VENV_BIN)/ruff format $(PYTHON_PATHS)

## format-check: Verify formatting without changing files
format-check:
	$(VENV_BIN)/ruff format --check $(PYTHON_PATHS)

## docker-build: Build the API Docker image
docker-build:
	docker build -f docker/Dockerfile.api -t tupletrouble-traffic-api:latest .

## docker-up: Start API container via docker compose (detached)
docker-up:
	docker compose up -d --build

## docker-down: Stop and remove compose services
docker-down:
	docker compose down

## docker-logs: Tail API container logs
docker-logs:
	docker compose logs -f api

## docker-health: Hit the API health endpoint
docker-health:
	curl -fsS http://localhost:8000/health

## dashboard: Launch the Streamlit monitoring dashboard
dashboard:
	$(VENV_BIN)/streamlit run dashboards/streamlit_app.py

## docs-api: Export the OpenAPI spec to docs/openapi.json
docs-api:
	$(PYTHON) scripts/export_openapi.py

## loadtest: Run a 1-minute headless Locust load test against a local API (TT-58)
loadtest:
	$(VENV_BIN)/locust -f scripts/locustfile.py --headless -u 50 -r 5 -t 1m --host http://localhost:8000

## simulate: Run the SUMO traffic simulation harness (TT-67/68/69)
simulate:
	$(PYTHON) scripts/run_simulation.py

## simulate-all: 4-way policy comparison (fixed/naive/max-pressure/proportional) — TT-71
simulate-all:
	$(PYTHON) -m simulation.control.compare --policies fixed,naive,max-pressure,proportional --rush-hour

## clean: Remove build artefacts, caches, and compiled files
clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	@echo "Clean complete."

help:
	@grep -E '^## ' Makefile | sed 's/^## //'
