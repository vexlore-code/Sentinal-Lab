# Sentinal-Lab

Incident-commander dashboard for the CHA-BAGAN OPS AI problem. It reads the corrected
fixtures, computes the R1 service-level indicator and the R2 attribution, and serves
them to a React UI.

## Requirements

- Python 3.11 with the packages in `requirements.txt`
- Node.js 20+ (npm)

## Run the backend

```bash
cd /Users/abdurrahmanmamun/Sentinal-Lab
source .venv/bin/activate        # first time: python3 -m venv .venv && pip install -r requirements.txt
uvicorn backend.api.main:app --reload --port 8000
```

Endpoints: `GET /health`, `GET /scenarios`, `GET /scenarios/{id}/slo`,
`GET /scenarios/{id}/attribution`, `GET /config/slo`.

## Run the frontend

```bash
cd frontend
npm install                      # first time only
npm run dev
```

Open http://localhost:5173. Vite proxies `/api` to http://localhost:8000, so the
frontend never hard-codes the backend URL.

## Test

```bash
.venv/bin/python -m pytest -q
```
