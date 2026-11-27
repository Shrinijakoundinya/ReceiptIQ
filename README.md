# ReceiptIQ — AI-Powered Receipt Intelligence Platform

> Transform unstructured receipt images into validated, searchable, and actionable expense records.

ReceiptIQ is an industry-grade financial document processing platform that couples computer vision OCR with multimodal LLMs, evidence-based confidence calibration, deterministic financial validation, and a human-in-the-loop review workflow.

---

## Architecture Overview

ReceiptIQ is engineered as a modular monorepo:

- **Frontend:** React 18, Vite, TypeScript, Tailwind CSS, Lucide icons.
- **Backend:** Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2.0 (asyncpg / psycopg2), Alembic.
- **Database:** PostgreSQL 16 (Decimal-safe financial storage).
- **Containerization:** Docker Compose for development and production orchestration.

---

## Quickstart

### Prerequisites
- Python 3.11+
- Node.js 20+ & npm
- Docker & Docker Compose

### 1. Local Development (Backend)
```bash
cd apps/backend
python -m venv .venv
# On Windows:
.\.venv\Scripts\activate
# On Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
python -m pytest tests -v
uvicorn app.main:app --reload --port 8000
```

### 2. Local Development (Frontend)
```bash
cd apps/frontend
npm install
npm run build
npm run dev
```

### 3. Docker Compose Orchestration
```bash
docker compose up -d --build
```
- Frontend: http://localhost:5173
- Backend API Docs: http://localhost:8000/api/v1/docs
- Health Check: http://localhost:8000/api/v1/health

---

## Attribution & Intellectual Property
See [UPSTREAM_ATTRIBUTION.md](docs/UPSTREAM_ATTRIBUTION.md) for details on design inspiration from the reference project `bhimrazy/receipt-ocr`.
