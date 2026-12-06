---
title: DPR Saarthi
emoji: 🛣️
colorFrom: orange
colorTo: green
sdk: docker
app_port: 7860
pinned: false
---
# DPR Saarthi

AI-assisted review of Detailed Project Reports (DPRs) for the NHAI Innovation Hackathon 8.0.

- Reviews a DPR against IRC/MoRTH reference baselines.
- Cross-validates supporting documents, anchored on the schedule.
- Produces evidence-linked observations (each marked for officer review) with severity, basis and suggested action.
- 4-level approval workflow with an approval log.
- Hindi / English toggle.
- Exports XLSX, DOCX and JSON.

## Architecture
One Flask process (`server/`, entry `server.app:app`) serves both the API and the prebuilt React UI (`ui/dist`; source in `ui/src`). Analyses run as background threads that the UI polls (`/api/jobs/<id>`). Runs, uploads and the approval log are stored on local disk in `store/`. Gemini is optional, server-side only, read from `GEMINI_API_KEY`.

## Run locally
    pip install -r requirements.txt
    python -m server.app          # http://localhost:8080 (PORT overrides)
Health check: `GET /api/health`. Optional: install the Tesseract binary for OCR of scanned pages.

## Deploy (Render, free)
`render.yaml` is a Blueprint. On render.com choose New, then Blueprint, select this repo, set the secret `GEMINI_API_KEY`, and deploy. Start command: `gunicorn -w 1 --threads 8 -t 300 -b 0.0.0.0:$PORT server.app:app` (must stay a single process with threads). Vercel cannot host the backend; it can only front the static UI and proxy `/api/*`.

## Documentation and tests
- `docs/CONCEPT_NOTE.docx` (concept note), `docs/TECHNICAL_DOCUMENTATION.docx` (architecture, validation logic, performance and accuracy, limitations, roadmap).
- `python tests/benchmark.py` runs the seeded-error benchmark on synthetic files (self-contained, no NHAI material needed) and rewrites `docs/BENCHMARK.md`.
- `tests/cross_e2e.py`, `tests/e2e.py` and the `tests/ui*.py` scripts were written against the NHAI sample files and need them (not distributed).

## Known limitations
- Demo sign-in is a single sign-on without storage or authentication (anyone can pick a level); it can be replaced by a database-backed login. Not for production use.
- The IRC/MoRTH baseline rests on one publicly available reference document; no official standards were provided to us. Officers can upload their own standards documents or rule packs.
- Severity definitions are our own assumptions about DPR issues, not a defined standard.
- Drawings are not analysed completely: OCR is limited because heavy ML/CV models were not available; geometry is not interpreted.
- One DPR is validated per run; simultaneous validation of multiple DPRs is future scope.
- Gemini features are optional and grounded in extracted evidence.
- Free hosting sleeps after ~15 min idle, has 512 MB RAM, resets disk on restart, and has no Tesseract (scanned-page OCR is off).

## Data policy
No NHAI sample documents are in this repository. Never commit `gemini_key.txt` or `.env`.

