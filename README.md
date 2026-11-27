# ReceiptIQ — AI-Powered Receipt Intelligence & Expense Analytics Platform

> Multi-tenant financial document ingestion, OpenCV preprocessing, Tesseract 5 OCR, evidence-grounded AI/heuristic extraction, human-in-the-loop review with immutable audit trails, and Decimal-safe expense analytics.

---

## 1. Key Capabilities

- **Secure Multi-Tenant Authentication & Isolation**: `bcrypt` password hashing, HS256 JWT authentication (Bearer header + `HttpOnly` cookie), sliding-window auth rate limiting, and strict `user_id` ownership enforcement across all reads, mutations, file downloads, duplicate scans, analytics, and exports.
- **Defensive File Ingestion & OpenCV Preprocessing**: Magic-byte signature verification (`JPEG`, `PNG`, `PDF`), 15 MB size limit, 50 MP decompression-bomb guard, 10-page PDF limit, SHA-256 & 64-bit perceptual dHash computation, and a modular OpenCV pipeline (`pypdfium2` rasterization, orientation check, resizing, grayscale, denoising, CLAHE contrast enhancement, adaptive thresholding, and deskewing).
- **Tesseract 5 OCR & Hybrid Extraction Engine**: Word-level bounding box extraction with composite `(page, block, paragraph, line)` reconstruction, paired with `OpenAIExtractor` (`gpt-4o-mini` compatible) and an automatic offline `RuleBasedExtractor` fallback.
- **Deterministic Financial Validation & Human Review**: Exact Python `Decimal` / PostgreSQL `NUMERIC(12, 2)` verification of $\text{Subtotal} + \text{Tax} - \text{Discount} + \text{Tip} = \text{Total}$ and line-item sums, versioned human corrections (`ReceiptCorrection`), immutable field-level audit logs (`ReceiptAuditLog`), approval blocking on unresolved discrepancies, and 3-tier tenant-scoped duplicate detection.
- **Real-Time Expense Analytics & Formula-Safe Exports**: Single-pass PostgreSQL CTE aggregations grouped strictly by currency (`overview`, `monthly-spending` with zero-spend months, `category-breakdown`, `top-merchants`, `recent-expenses`, and daily/weekly/monthly `spending-trends`), plus `receipts.csv`, `receipts.json`, and `summary.csv` downloads with CWE-1236 spreadsheet formula-injection neutralization.

---

## 2. Architecture & Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend API** | Python 3.11, FastAPI 0.115, Pydantic v2, Uvicorn |
| **Database & ORM** | PostgreSQL 16 (`NUMERIC(12,2)`), SQLAlchemy 2.0 (`asyncpg`), Alembic |
| **Computer Vision & OCR** | OpenCV (`opencv-python-headless`), Pillow, `pypdfium2`, `pypdf`, Tesseract 5 (`pytesseract`) |
| **Security** | `bcrypt`, `PyJWT` (HS256), HTTP Security Headers Middleware, CWE-1236 CSV Sanitizer |
| **Frontend SPA** | React 18, TypeScript 5, Vite 5, Tailwind CSS 3, Lucide Icons |
| **Infrastructure & CI** | Docker Compose (`docker-compose.yml` & `docker-compose.prod.yml`), GitHub Actions CI |

Detailed technical documentation is maintained in `docs/`:
- [System Architecture](docs/ARCHITECTURE.md)
- [Security Controls & Threat Model](docs/SECURITY.md)
- [OCR & Extraction Evaluation Report](docs/EVALUATION.md)
- [Production Deployment & Operations Guide](docs/DEPLOYMENT.md)
- [Architecture Decision Records (ADRs)](docs/TECHNICAL_DECISIONS.md)
- [Upstream Attribution & License Notice](docs/UPSTREAM_ATTRIBUTION.md)

---

## 3. Application User Interface Views

When running locally at `http://localhost:5173`, the React 18 + TypeScript single-page application provides four integrated views:

1. **Authentication & Workspace Sign-In (`AuthView.tsx`)**: Dual-tab Sign In / Create Account interface backed by `/api/v1/auth/login` and `/api/v1/auth/register` with JWT Bearer and `HttpOnly` cookie session management.
2. **Financial Intelligence & Expense Analytics (`AnalyticsDashboard.tsx`)**: Real-time SQL-backed dashboard with 6 overview KPI cards, multi-currency isolation switcher, monthly spending bar chart (including zero-spend months), granular daily/weekly/monthly trend series, category distribution bar, top merchants ranking, recent approved expenses table, date/category/currency filter bar, and one-click CSV/JSON/Summary export downloads.
3. **Receipt Ledger & Ingestion History (`ReceiptHistory.tsx`)**: Paginated, filterable ledger with drag-and-drop / file-picker receipt upload (`JPEG`, `PNG`, `PDF`), status filters (`needs_review`, `approved`, `rejected`, `uploaded`), merchant search, and category filter.
4. **Human-in-the-Loop Receipt Review (`ReceiptImageViewer.tsx` + `ReceiptReviewForm.tsx`)**: Split-screen workspace pairing a zoomable/rotatable receipt document preview with editable header & line-item fields, live arithmetic discrepancy warnings, duplicate candidate alerts, category selector, Approve/Reject workflow controls, and an expandable immutable audit trail.

---

## 4. Quickstart & Local Setup

### Option A: Docker Compose (Recommended)
```bash
cp .env.example .env
docker compose up -d --build
```
- **Frontend UI**: `http://localhost:5173`
- **Backend API & OpenAPI Docs**: `http://localhost:8001/api/v1/docs`
- **Liveness & Readiness Probes**: `http://localhost:8001/api/v1/health` and `http://localhost:8001/api/v1/ready`

### Option B: Local Host Development
**Backend (Python 3.11+):**
```bash
cd apps/backend
python -m venv .venv
# Windows:
.\.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8001
```

**Frontend (Node.js 20+):**
```bash
cd apps/frontend
npm install
npm run build
npm run dev
```

---

## 5. Testing & Reproducible Benchmarking

Run the complete 73-test backend suite inside the Docker container (includes real Tesseract 5 OCR, authentication, multi-tenant isolation, human review, analytics, exports, and security hardening):
```bash
docker exec receiptiq-backend pytest tests -v
```

Run the reproducible OCR & extraction evaluation pipeline:
```bash
docker exec -e PYTHONPATH=/app receiptiq-backend python scripts/evaluate_pipeline.py
```

Run the database, API latency, and memory performance benchmark:
```bash
docker exec -e PYTHONPATH=/app receiptiq-backend python scripts/benchmark_performance.py
```

---

## 6. Known Limitations

1. **No Live FX Conversion**: Multi-currency ledgers isolate totals strictly by ISO currency code (`USD`, `EUR`, etc.) rather than applying fluctuating foreign-exchange conversion rates.
2. **Heuristic Confidence Scores**: OCR and extraction confidence values are multi-signal heuristic scores used to route uncertain receipts (`< 0.70`) to human review, not calibrated statistical probabilities.
3. **Single-Node Rate Limiting**: The sliding-window auth rate limiter operates in process memory; multi-node horizontal deployments should place an API gateway or reverse-proxy rate limiter upstream.

---

## 7. Attribution & License

See [docs/UPSTREAM_ATTRIBUTION.md](docs/UPSTREAM_ATTRIBUTION.md) for attribution and MIT License notices regarding the upstream reference repository [`bhimrazy/receipt-ocr`](https://github.com/bhimrazy/receipt-ocr).
