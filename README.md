# PolicyLens AI

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Frontend: Next.js](https://img.shields.io/badge/frontend-Next.js-black.svg)](frontend)
[![Backend: FastAPI](https://img.shields.io/badge/backend-FastAPI-009688.svg)](backend)
[![Live demo](https://img.shields.io/badge/demo-live-brightgreen.svg)](https://policylens-ai-dun.vercel.app)

> Understand your insurance before you need it.

PolicyLens AI reads a health insurance policy PDF and explains it in plain language: what's covered, what's excluded (and under what conditions), waiting periods, and sub-limits — every fact traceable back to the exact clause and page it came from, never guessed. It also includes "Ask Your Policy AI" (a RAG-based chat scoped to your own policy) and a What-If Claim Simulator that estimates a claim's payout with a step-by-step, cited calculation trace.

**Live demo:** [policylens-ai-dun.vercel.app](https://policylens-ai-dun.vercel.app) (frontend on Vercel, backend on Render — both free tier, so expect a cold-start delay on the first request after idling).

Foundation docs live in [docs/](docs/): [PRD](docs/PRD.md), [TRD](docs/TRD.md), [Database Schema](docs/DATABASE_SCHEMA.md), [Design System](docs/DESIGN_SYSTEM.md), [App Flow](docs/APP_FLOW.md), [Build Order](docs/BUILD_ORDER.md). AI coding guardrails are in [.cursorrules](.cursorrules) — read it before touching anything related to the claim simulator or AI-generated UI text.

## Repo layout

```
docs/        Foundation documentation (read first)
frontend/    Next.js + React + TypeScript + Tailwind + shadcn/ui
backend/     FastAPI + SQLAlchemy + Alembic, Python 3.11
docker-compose.yml   Optional containerized Postgres+pgvector/Redis (not required locally — see below)
```

## Local development setup

Two paths for Postgres/Redis: native via Homebrew (macOS), or Docker (`docker-compose.yml`), for whichever you have set up.

### Database (native Homebrew path)

```bash
brew install postgresql@17 pgvector redis tesseract
brew services start postgresql@17
brew services start redis
createdb policylens_dev
psql policylens_dev -c "CREATE EXTENSION IF NOT EXISTS vector;"
psql policylens_dev -c "CREATE EXTENSION IF NOT EXISTS pgcrypto;"
```

pgvector's Homebrew bottle is built against Postgres 17/18, not 16 — if you have `postgresql@16` running, stop it first (`brew services stop postgresql@16`) or the `vector` extension won't load.

Redis backs OTP request/verify rate limiting (`app/core/rate_limit.py`); Tesseract is the local OCR engine for scanned/photographed policies (`eng` language data only — `brew install tesseract-lang` for others). The ingestion pipeline itself runs in-process via FastAPI's `BackgroundTasks` (not a separate Celery worker — see docs/BUILD_ORDER.md Milestone 4 for why), so there's no separate worker process to start.

### Database (Docker path, alternative)

```bash
docker compose up -d
```

### Backend

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # adjust DATABASE_URL if not using the default
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Health check: `curl http://localhost:8000/health`

No separate worker process to start — OCR/extraction/embedding/LLM structuring run in-process via FastAPI's `BackgroundTasks` after the upload request returns (see docs/BUILD_ORDER.md Milestone 4).

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Opens at `http://localhost:3000`.

## Current status

All three core MVP milestones (docs/BUILD_ORDER.md numbering) are built, deployed to production, and verified end-to-end: **Policy Decoder** (upload → OCR/native-text extraction → LLM structuring → coverage/exclusions/waiting periods/sub-limits, each with a confidence label and a source-clause citation), **Ask Your Policy AI** (RAG chat hard-scoped to one policy at a time, with a genuine "not addressed in your policy" state and zero cross-policy leakage), and the **What-If Claim Simulator** (a deterministic rules engine — zero LLM in the payout math — with a step-by-step calculation trace, source citations, and confidence badges).

The accuracy audit ran against 8 real policy documents from 8 different Indian insurers (not synthetic fixtures) — see [docs/ACCURACY_AUDIT.md](docs/ACCURACY_AUDIT.md) and [docs/GROUND_TRUTH_DATASET.md](docs/GROUND_TRUTH_DATASET.md). Simulator dogfooding against those same 8 documents is tracked in [docs/SIMULATOR_DOGFOODING.md](docs/SIMULATOR_DOGFOODING.md).

Milestone 4 (production hardening — rate limiting, admin metrics, structured feedback capture, real object storage) is done; what's left before a wider launch is the validation cohort itself (50–100 real policyholders) and closing the last couple of dogfooding gaps. Milestone 5 (multi-policy comparison, Claim Readiness Assistant, regional-language output) is intentionally not started yet — see docs/BUILD_ORDER.md for the full roadmap and gate criteria between milestones.

### Demo accounts

No seed users — sign in with any email via `/login`. In local development (no `EMAIL_PROVIDER` set), the OTP code is returned directly in the API response (`debug_code`) instead of being emailed, so you can log in without configuring Brevo.

### Smoke test

[backend/scripts/smoke_test.py](backend/scripts/smoke_test.py) exercises the full signed-in flow — login → upload → analysis → a cited chat answer — against a real, running API. Run it after every deploy:

```bash
python backend/scripts/smoke_test.py --base-url https://policylens-api-anqb.onrender.com --email <dedicated test account> --otp-code <code from that inbox>
```

Against local dev (`EMAIL_PROVIDER` unset) it needs no `--otp-code` — it reads the API's `debug_code` automatically. Run `python backend/scripts/smoke_test.py --help` for every option.

## Contributing

Issues and PRs are welcome. Before working on the claim simulator or any AI-generated UI text, read [.cursorrules](.cursorrules) — it encodes the accuracy/citation guarantees this project exists to keep. For anything nontrivial, open an issue first to discuss the approach; [docs/BUILD_ORDER.md](docs/BUILD_ORDER.md) has the roadmap and what's intentionally deferred.

## Disclaimer

PolicyLens AI explains your policy's own stated terms and estimates claim outcomes based on them — it is not insurance, financial, or legal advice, and every answer is meant to be verified against your actual policy document before you rely on it for a real claim.

## License

[MIT](LICENSE)
