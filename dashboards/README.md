# Streamlit monitoring dashboard

Sprint 3 (TT-61) operator dashboard for the tupletrouble-traffic API. Four
tabs covering live predictions, model comparison, drift status, and system
health. All file access is defensive — the app runs on a fresh clone with
no models, no drift reports, and no API running.

## Tabs

| Tab                | What it does                                                                  |
| ------------------ | ----------------------------------------------------------------------------- |
| Live Predictions   | POSTs payloads to `/predict` and plots a rolling prediction series.            |
| Model Comparison   | Reads any JSON metrics files under `models/` and renders a comparison table. |
| Drift Status       | Surfaces the latest report in `reports/drift/` (HTML or JSON).                 |
| System Health      | Pings `/health`, shows model version/source, and last drift snapshot.         |

## Run

Install the dashboard extras and launch:

```bash
pip install -e ".[dashboard]"
make dashboard
# or directly:
streamlit run dashboards/streamlit_app.py
```

Configure the target API base URL in the sidebar (default
`http://localhost:8000`).

## Screenshot

![dashboard screenshot placeholder](screenshot.png)

_Replace `screenshot.png` with a real screenshot once the API is up and the
dashboard has live predictions in its history._
