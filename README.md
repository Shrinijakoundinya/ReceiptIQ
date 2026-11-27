# ReceiptIQ — Multi-Tenant AI Receipt Intelligence & Expense Analytics Platform

![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI 0.115](https://img.shields.io/badge/FastAPI-0.115.5-009688?logo=fastapi&logoColor=white)
![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![SQLAlchemy 2.0](https://img.shields.io/badge/SQLAlchemy-2.0.36-D71F00?logo=sqlalchemy&logoColor=white)
![React 18](https://img.shields.io/badge/React-18.3.1-61DAFB?logo=react&logoColor=black)
![TypeScript 5.6](https://img.shields.io/badge/TypeScript-5.6.3-3178C6?logo=typescript&logoColor=white)
![Tailwind CSS 3.4](https://img.shields.io/badge/Tailwind_CSS-3.4.15-06B6D4?logo=tailwindcss&logoColor=white)
![Tesseract 5](https://img.shields.io/badge/OCR-Tesseract_5_%2B_OpenCV-5C3EE8)
![Tests 73 Passing](https://img.shields.io/badge/Tests-73_Passed-10B981)
![License MIT Attribution](https://img.shields.io/badge/Attribution-MIT_Preserved-blue)

> **Transform unstructured receipt images and PDFs into mathematically reconciled, human-audited, multi-currency financial records.**

---

## Table of Contents

1. [Project Introduction](#1-project-introduction)
2. [Visual Architecture & Workflow Previews](#2-visual-architecture--workflow-previews)
3. [Implemented Feature Overview](#3-implemented-feature-overview)
4. [Technology Stack](#4-technology-stack)
5. [System Architecture & Data Flow](#5-system-architecture--data-flow)
6. [Local Setup & Docker Quickstart (Windows & Linux/macOS)](#6-local-setup--docker-quickstart-windows--linuxmacos)
7. [OCR, Extraction & Performance Evaluation](#7-ocr-extraction--performance-evaluation)
8. [Security Architecture](#8-security-architecture)
9. [Project Limitations & Known Risks](#9-project-limitations--known-risks)
10. [Upstream Attribution & License](#10-upstream-attribution--license)
11. [Documentation & Diagrams Navigation](#11-documentation--diagrams-navigation)

---

## 1. Project Introduction

### The Problem
Most OCR and LLM receipt-extraction demos treat document processing as a one-shot text-generation task: an image is sent to an OCR binary or vision LLM and the output is saved directly. In real financial and expense-management systems, that approach breaks down because:
- **Arithmetic Hallucinations & OCR Noise:** Misread decimal points or missing tax lines routinely produce totals where $\text{Subtotal} + \text{Tax} - \text{Discount} + \text{Tip} \neq \text{Total}$.
- **External API Fragility:** Relying solely on a commercial LLM API introduces network latency spikes, rate limits (HTTP 429), and outages, and prevents deterministic offline CI testing.
- **Compliance & Audit Deficits:** Financial records require versioned human corrections, immutable field-level audit logs, and an approval gate that blocks records with unresolved mathematical discrepancies.
- **Multi-Tenant & Multi-Currency Risks:** Multi-user platforms must prevent cross-tenant data leakage (including side-channel duplicate-detection leaks), avoid IEEE 754 floating-point drift, and never sum distinct currencies (`USD`, `EUR`, etc.) into a single combined number.

### What ReceiptIQ Does & Who Would Use It
**ReceiptIQ** is a full-stack, multi-tenant receipt intelligence and expense management platform designed for finance operations teams, accountants, and organizations automating employee expense reporting. Users upload JPEG, PNG, or PDF receipts, inspect automated OCR and structured extraction results alongside mathematical validation warnings and duplicate alerts, apply versioned field-level corrections with a full audit trail, approve reconciled expenses, and analyze spending trends across currencies and categories with formula-safe CSV and JSON exports.

### What Makes the Implementation Technically Interesting
- **Hybrid OCR-Grounded Extraction with Offline Fallback:** Couples a 10-stage OpenCV preprocessor and Tesseract 5 word-box extraction (`image_to_data`) with an OpenAI-compatible LLM extractor that automatically falls back to a deterministic layout/regex parser (`RuleBasedExtractor`) when offline or unconfigured.
- **Strict `Decimal` Financial Reconciliation:** Uses Python `decimal.Decimal` and PostgreSQL `NUMERIC(12, 2)` end-to-end—verifying header equations and line-item sums within $\pm 0.02$ rounding tolerance and blocking approval of inconsistent records.
- **Single-Pass PostgreSQL `DISTINCT ON` CTE Analytics:** Resolves the highest-version human correction (`ReceiptCorrection`) over the initial extraction (`Receipt`) in a single SQL query without double-counting receipts or introducing N+1 loops.
- **Privacy-Preserving 3-Tier Duplicate Detection:** Combines SHA-256 exact hashing, 64-bit perceptual difference hashing (`dHash`, Hamming distance $\le 10$), and transaction metadata matching strictly within the authenticated user's tenant boundary.

---

## 2. Visual Architecture & Workflow Previews

Editable Mermaid diagram sources are stored in [`docs/diagrams/`](docs/diagrams/):
- [System Architecture (`docs/diagrams/system_architecture.mmd`)](docs/diagrams/system_architecture.mmd)
- [Receipt Processing Workflow (`docs/diagrams/receipt_processing_workflow.mmd`)](docs/diagrams/receipt_processing_workflow.mmd)
- [Database Entity-Relationship Diagram (`docs/diagrams/database_er_diagram.mmd`)](docs/diagrams/database_er_diagram.mmd)
- [Authentication & Tenant Isolation Sequence (`docs/diagrams/auth_and_tenant_isolation.mmd`)](docs/diagrams/auth_and_tenant_isolation.mmd)

### System Architecture Diagram
```mermaid
flowchart TB
    subgraph Frontend["React 18 + TypeScript + Vite SPA (Port 5173)"]
        AuthUI["AuthView (Login / Register)"]
        AuthCtx["AuthContext (JWT Bearer + HttpOnly Cookie)"]
        DashUI["AnalyticsDashboard (KPIs, Multi-Currency Charts, Exports)"]
        LedgerUI["ReceiptHistory (Paginated Ledger, Search & Upload)"]
        ReviewUI["ReceiptImageViewer + ReceiptReviewForm (Split-Screen Review & Audit)"]
    end

    subgraph Backend["FastAPI Backend + SecurityHardeningMiddleware (Port 8001)"]
        RouterAuth["/api/v1/auth (Register, Login, Me, Logout + Sliding-Window Rate Limiter)"]
        Deps["get_current_user Dependency (HS256 JWT Verification & Active User Check)"]
        RouterReceipts["/api/v1/receipts (Upload, Process, Extract, Review, Correct, Approve, Reject)"]
        RouterCategories["/api/v1/categories (System Expense Taxonomy)"]
        RouterAnalytics["/api/v1/analytics (Overview, Monthly, Categories, Merchants, Recent, Trends)"]
        RouterExports["/api/v1/exports (receipts.csv, receipts.json, summary.csv)"]
        RouterHealth["/api/v1/health & /api/v1/ready (Liveness & Readiness Probes)"]
    end

    subgraph CoreServices["Domain & Processing Services"]
        StorageSvc["StorageService (Magic-Byte Check, 50MP Bomb Guard, SHA-256, 64-bit dHash)"]
        Preproc["OpenCV ImagePreprocessor (pypdfium2, Resize, Grayscale, Denoise, CLAHE, Deskew)"]
        OCREngine["OCREngine (Tesseract 5 image_to_data / MockOCREngine)"]
        ExtractorFactory["Extractor Engine (OpenAIExtractor Primary + RuleBasedExtractor Fallback)"]
        Validator["FinancialValidator (Decimal Arithmetic) + ConfidenceEvaluator (Heuristic Score)"]
        ReviewSvc["ReviewService (Versioned Corrections, Approval Gate, Immutable Audit Trail)"]
        DupSvc["DuplicateDetectionService (Tenant-Scoped SHA-256, dHash & Metadata Scan)"]
        AnalyticsSvc["AnalyticsService (PostgreSQL DISTINCT ON Latest-Correction CTEs)"]
        ExportSvc["ExportService (CSV Formula-Injection Sanitizer & JSON Serializer)"]
    end

    subgraph Persistence["Storage & Persistence Layer"]
        Postgres[("PostgreSQL 16 (NUMERIC(12,2) Financial Tables)")]
        FileVol[("Managed Receipt Volume (/app/storage/receipts/<receipt_uuid>/)")]
    end

    AuthUI --> AuthCtx
    DashUI --> AuthCtx
    LedgerUI --> AuthCtx
    ReviewUI --> AuthCtx
    AuthCtx --> RouterAuth
    AuthCtx --> Deps
    Deps --> RouterReceipts
    Deps --> RouterCategories
    Deps --> RouterAnalytics
    Deps --> RouterExports
    RouterReceipts --> StorageSvc
    RouterReceipts --> Preproc
    Preproc --> OCREngine
    RouterReceipts --> ExtractorFactory
    ExtractorFactory --> Validator
    RouterReceipts --> ReviewSvc
    ReviewSvc --> DupSvc
    RouterAnalytics --> AnalyticsSvc
    RouterExports --> ExportSvc
    StorageSvc --> FileVol
    StorageSvc --> Postgres
    OCREngine --> Postgres
    Validator --> Postgres
    ReviewSvc --> Postgres
    AnalyticsSvc --> Postgres
    ExportSvc --> Postgres
```

### Receipt Processing & Human-in-the-Loop Workflow
```mermaid
flowchart LR
    Upload["1. Upload\n(JPEG/PNG/PDF)"] --> Validate["2. Magic-Byte,\n50MP & SHA-256 Check"]
    Validate --> Preproc["3. OpenCV\nPreprocessor"]
    Preproc --> OCR["4. Tesseract 5\nWord-Box OCR"]
    OCR --> Extract["5. AI / Rule-Based\nFallback Extraction"]
    Extract --> MathVal["6. Decimal Math &\nConfidence Eval"]
    MathVal -->|"Valid & Conf >= 0.70"| Completed["completed"]
    MathVal -->|"Discrepancy or Conf < 0.70"| NeedsReview["needs_review"]
    Completed --> Review["7. Split-Screen\nHuman Review"]
    NeedsReview --> Review
    Review -->|"PUT /correct"| Correction["Versioned Correction\n+ Immutable Audit Log"]
    Correction --> Review
    Review -->|"POST /approve\n(Requires Valid Math)"| Approved["8. approved"]
    Review -->|"POST /reject"| Rejected["rejected"]
    Approved --> Analytics["9. Multi-Currency SQL Analytics\n& CSV/JSON Exports"]
```

### Interactive UI Gallery (Live Application Screenshots)

Genuine screenshots captured from the running ReceiptIQ application (`http://localhost:5173`) populated with synthetic demonstration data:

#### 1. Analytics Dashboard
Real-time SQL-backed financial analytics displaying 6 KPI overview cards, multi-currency ledger selector (`USD` / `EUR`), monthly spending trend bar chart (including zero-spend months), granular daily/weekly/monthly trend series, category distribution bar, top merchants ranking, recent approved expenses activity table, date/category/currency filters, and CSV/JSON/Summary export controls:

![ReceiptIQ Analytics Dashboard](docs/assets/screenshots/01-analytics-dashboard.png)

#### 2. Receipt Ledger
Paginated, multi-tenant receipt ledger with merchant search, status filter pills (`All`, `Needs Review`, `Approved`, `Rejected`, `Uploaded`), category filter dropdown, confidence scores, and quick-review actions:

![ReceiptIQ Receipt Ledger](docs/assets/screenshots/02-receipt-ledger.png)

#### 3. Receipt Review (Split-Screen Human-in-the-Loop Verification & Audit Trail)
Split-screen human review workspace pairing the left-pane document viewer (zoom, rotate, reset, image/PDF preview) with right-pane duplicate warnings, `Decimal` arithmetic reconciliation status, editable merchant/transaction/financial fields, line-item editor, expandable chronological audit history (`Full Historical Audit Trail`), and Approve/Reject workflow controls:

![ReceiptIQ Split-Screen Receipt Review](docs/assets/screenshots/03-receipt-review.png)

#### 4. Authentication
Multi-tenant workspace Sign In and Create Account interface backed by `bcrypt` password verification, HS256 JWT tokens, and sliding-window brute-force rate limiting:

![ReceiptIQ Authentication Interface](docs/assets/screenshots/04-authentication.png)

#### 5. Receipt Processing & Needs-Review Queue
Receipt upload and ingestion action bar (`JPEG`, `PNG`, `PDF` with magic-byte validation, OpenCV preprocessing, and Tesseract 5 OCR) filtered to active `Needs Review` documents awaiting human verification:

![ReceiptIQ Receipt Processing and Review Queue](docs/assets/screenshots/05-receipt-processing.png)

---

## 3. Implemented Feature Overview

| Capability | Implementation Summary |
| :--- | :--- |
| **1. Secure Image & PDF Upload** | Accepts `JPEG`, `PNG`, and `PDF` ($\le 15\text{ MB}$); inspects canonical magic-byte headers; validates image dimensions ($\le 10000\times 10000$, $\le 50\text{ MP}$) and unencrypted PDF page counts ($\le 10$ pages); stores files under UUID paths outside public web roots. |
| **2. OpenCV Image Preprocessing** | 10-stage pipeline (`app/processors/image.py`): PDF rasterization via `pypdfium2` (200 DPI), orientation detection, bounded resizing, grayscale conversion, Gaussian/bilateral denoising, CLAHE contrast enhancement, adaptive thresholding, deskewing, and safe fallback. |
| **3. Word-Level OCR & Coordinates** | `TesseractOCREngine` (`app/ocr/tesseract.py`) extracts word-level bounding boxes (`left`, `top`, `width`, `height`), token confidences (`0–100`), and composite `(page, block, paragraph, line)` text breaks via `pytesseract.image_to_data`. |
| **4. Provider-Agnostic AI Extraction** | `BaseReceiptExtractor` interface with `OpenAIExtractor` (`gpt-4o-mini` compatible JSON schema extraction grounded in OCR text and word boxes) and `MockLLMExtractor` for deterministic testing. |
| **5. Deterministic Fallback Parser** | `RuleBasedExtractor` (`app/extractors/rule_based.py`) automatically parses merchant, date, currency, subtotal, tax, discount, tip, total, and line items offline whenever no LLM API key is configured or an external call fails. |
| **6. `Decimal` Financial Validation** | `FinancialValidator` (`app/validators/financial.py`) verifies $\text{Subtotal} + \text{Tax} - \text{Discount} + \text{Tip} = \text{Total}$, $\sum \text{Line Items} = \text{Subtotal}$, and $\text{Qty} \times \text{Unit Price} = \text{Line Total}$ using Python `Decimal` within $\pm 0.02$ tolerance. |
| **7. Human Review & Approval Gate** | Supports lifecycle states (`uploaded`, `queued`, `processing`, `needs_review`, `completed`, `approved`, `rejected`, `failed`) and blocks approval (`HTTP 422`) if critical arithmetic discrepancies remain unresolved. |
| **8. Versioned Corrections & Audit Trail** | Preserves original `ReceiptExtraction` records unmodified; stores human edits as versioned `ReceiptCorrection` (`v1, v2, ...`) snapshots and records immutable `ReceiptAuditLog` entries for every changed field (`old_value` $\rightarrow$ `new_value`). |
| **9. 3-Tier Duplicate Detection** | `DuplicateDetectionService` (`app/services/duplicates.py`) identifies `EXACT_FILE` (SHA-256), `PERCEPTUAL_SIMILARITY` (64-bit dHash Hamming distance $\le 10$), and `METADATA_MATCH` candidates strictly within the user's own receipts. |
| **10. Expense Categorization** | Seeds 10 standard expense categories (`groceries`, `food-and-dining`, `transportation`, `healthcare`, `shopping`, `utilities`, `travel`, `education`, `entertainment`, `other`) with keyword auto-classification and audited manual reassignment. |
| **11. JWT & Cookie Authentication** | `bcrypt` password hashing (`app/core/security.py`), HS256 JWT tokens with configurable expiry, dual Bearer header and `HttpOnly` cookie delivery, and `/api/v1/auth/{register,login,me,logout}` endpoints. |
| **12. Strict Multi-Tenant Isolation** | Every receipt, OCR, extraction, review, duplicate scan, analytics query, and export enforces `Receipt.user_id == current_user.id`, returning `404 Not Found` on cross-tenant access attempts. |
| **13. Real-Time Analytics Dashboard** | Six `/api/v1/analytics/*` endpoints (`overview`, `monthly-spending`, `category-breakdown`, `top-merchants`, `recent-expenses`, `spending-trends`) powered by single-pass PostgreSQL `DISTINCT ON` latest-correction CTEs. |
| **14. Multi-Currency Financial Integrity** | Groups all financial totals by uppercase ISO 4217 currency code (`USD`, `EUR`, etc.), providing per-currency breakdowns (`by_currency`) without ever summing distinct currencies together. |
| **15. Formula-Safe CSV & JSON Exports** | `/api/v1/exports/{receipts.csv,receipts.json,summary.csv}` supporting date, category, currency, and status filtering with CWE-1236 spreadsheet formula-injection neutralization (`sanitize_csv_text`). |
| **16. Defensive Security Hardening** | Startup production secret validator, sliding-window auth rate limiter (`429`), HTTP security headers middleware, `Content-Length` envelope check (`413`), storage path-traversal containment, and non-root container execution (`appuser`). |
| **17. Reproducible Evaluation Pipeline** | Self-contained scripts (`evaluate_pipeline.py` and `benchmark_performance.py`) measuring OCR CER/WER, field-level extraction Precision/Recall/F1, preprocessing memory, and SQL API latency. |

---

## 4. Technology Stack

Verified directly against [`apps/backend/requirements.txt`](apps/backend/requirements.txt) and [`apps/frontend/package.json`](apps/frontend/package.json):

| Category | Technologies & Pinned Versions |
| :--- | :--- |
| **Frontend** | React `18.3.1`, TypeScript `5.6.3`, Vite `5.4.11`, Tailwind CSS `3.4.15`, Lucide React `0.460.0`, `clsx` `2.1.1`, `tailwind-merge` `2.5.4` |
| **Backend** | Python `3.11`, FastAPI `0.115.5`, Pydantic `2.10.3`, Pydantic Settings `2.6.1`, Uvicorn `0.32.1`, HTTPX `0.28.1`, `python-multipart` `0.0.19` |
| **AI/ML & OCR** | Tesseract OCR `5.x` (`pytesseract` `0.3.13`), OpenCV Headless (`opencv-python-headless` `4.10.0.84`), Pillow `11.0.0`, `pypdfium2` `4.30.0`, `pypdf` `5.1.0`, NumPy `2.1.3` |
| **Database & Migrations** | PostgreSQL `16-alpine`, SQLAlchemy `2.0.36` (`asyncpg` `0.30.0` + `psycopg2-binary` `2.9.10`), Alembic `1.14.0` |
| **Authentication & Security** | `bcrypt` `4.2.1`, `PyJWT` `2.10.1` (HS256), `SecurityHardeningMiddleware`, CWE-1236 CSV Sanitizer |
| **Infrastructure & Deployment** | Docker & Docker Compose (`docker-compose.yml` + `docker-compose.prod.yml`), non-root Linux container runtime |
| **Testing & CI/CD** | `pytest` `8.3.4`, `pytest-asyncio` `0.24.0`, Starlette `TestClient`, GitHub Actions CI (`.github/workflows/ci.yml`) |

---

## 5. System Architecture & Data Flow

### Database Persistence Model
All financial columns are stored as PostgreSQL `NUMERIC(12, 2)` and mapped to Python `Decimal`. Full entity-relationship details are available in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and [`docs/diagrams/database_er_diagram.mmd`](docs/diagrams/database_er_diagram.mmd):

```mermaid
erDiagram
    users ||--o{ receipts : "owns (user_id)"
    expense_categories ||--o{ receipts : "classifies (category_id)"
    receipts ||--o{ receipt_files : "stores physical files"
    receipts ||--o| ocr_results : "1:1 raw OCR & word boxes"
    receipts ||--o| receipt_extractions : "1:1 structured extraction"
    receipts ||--o{ receipt_corrections : "1:N versioned human edits"
    receipts ||--o{ receipt_audit_logs : "1:N immutable audit trail"
```

### Authentication & Multi-Tenant Isolation Model
1. Users authenticate via `POST /api/v1/auth/register` or `POST /api/v1/auth/login` (`bcrypt` password verification).
2. The backend issues a signed HS256 JWT (`sub = str(user.id)`) in the JSON payload and sets an `HttpOnly` (`SameSite=Lax`) cookie (`receiptiq_access_token`).
3. Every private endpoint depends on `get_current_user` (`app/api/deps.py`), which validates the token signature and expiry and confirms the user exists and `is_active == True`.
4. Every SQL query and mutation filters by `Receipt.user_id == current_user.id`. Any attempt to access another tenant's receipt returns `404 Not Found`, and duplicate detection (`DuplicateDetectionService`) scans strictly within `Receipt.user_id == owner_id`.

---

## 6. Local Setup & Docker Quickstart (Windows & Linux/macOS)

### Prerequisites
- **Docker Desktop** (with Docker Compose v2)
- *(Optional for bare-metal host execution)*: **Python 3.11+** and **Node.js 20+**

### 1. Clone & Configure Environment
```powershell
git clone https://github.com/Shrinijakoundinya/ReceiptIQ.git
cd ReceiptIQ
Copy-Item .env.example .env
```
*(On Linux/macOS, use `cp .env.example .env`. The default `.env.example` contains safe local development placeholders and requires no commercial API keys.)*

### 2. Start the Full Stack with Docker Compose
```powershell
docker compose up -d --build
```

### 3. Verify Database Migrations & Service Readiness
```powershell
docker exec receiptiq-backend alembic upgrade head
docker exec receiptiq-backend alembic current
# Expected output: 0004_review_and_expenses (head)

curl.exe http://localhost:8001/api/v1/ready
# Expected output: {"status":"healthy","service":"ReceiptIQ","version":"0.7.0","database":"connected","environment":"development"}
```

### 4. Access the Application
- **Frontend Web Application:** `http://localhost:5173`
- **Backend OpenAPI / Swagger UI:** `http://localhost:8001/api/v1/docs`
- **Health & Readiness Endpoints:** `http://localhost:8001/api/v1/health` and `http://localhost:8001/api/v1/ready`

### 5. Execute the Automated Test & Benchmark Suites
```powershell
# Run all 73 backend tests (including real Tesseract 5 OCR) inside the container:
docker exec receiptiq-backend pytest tests -v

# Run the reproducible OCR & extraction evaluation pipeline:
docker exec -e PYTHONPATH=/app receiptiq-backend python scripts/evaluate_pipeline.py

# Run the 50-receipt SQL/API latency and preprocessing memory benchmark:
docker exec -e PYTHONPATH=/app receiptiq-backend python scripts/benchmark_performance.py

# Run frontend TypeScript check and production bundle build:
npm --prefix apps/frontend run build
```

### 6. Shutdown Instructions
```powershell
# Stop containers while preserving database and receipt storage volumes:
docker compose down

# Stop containers and wipe volumes for a clean reset:
docker compose down -v
```

---

## 7. OCR, Extraction & Performance Evaluation

Complete methodology and metric definitions are documented in [`docs/EVALUATION.md`](docs/EVALUATION.md).

### A. Evaluation Cohorts & Ground-Truth Distinction
| Cohort | Samples | Description & Provenance | Ground-Truth Accuracy Status |
| :--- | :---: | :--- | :--- |
| **Cohort A (Synthetic Ground-Truth)** | `10` receipts (`EVAL-001`..`EVAL-010`) | Programmatically rendered `800x1000` PNGs (24px typography, 20 line items) in `scripts/evaluate_pipeline.py`, separate from `tests/fixtures.py`. | **Evaluated** (Exact ground truth known by construction). |
| **Cohort B (Real-World Demo Images)** | `3` images | Unlabelled demo receipts from upstream `bhimrazy/receipt-ocr` (`images/`, MIT License). | **NOT EVALUATED** (Operational latency & word counts measured; CER/WER/field accuracy not evaluated because no verified human ground-truth labels exist). |
| **Cohort C (Commercial LLM)** | `0` live calls | `OpenAIExtractor` (`gpt-4o-mini` client). | **NOT EVALUATED** (Offline reproducible evaluation mode without paid API calls). |

### B. Verified Results on Cohort A (`N = 10` Synthetic Receipts, Real Tesseract 5 + `RuleBasedExtractor`)
- **OCR Metrics:**
  - **Mean Character Error Rate (CER):** `0.0030` (`0.30%`)
  - **Mean Word Error Rate (WER):** `0.0313` (`3.13%`)
  - **Mean Preprocessing + OCR Latency:** `148.16 ms`
  - **OCR Failure Rate:** `0.0000` (`0.0%`)
  - **Mean Uncalibrated OCR Confidence:** `94.65 / 100.0`
- **End-to-End Field Extraction (`Tesseract 5 -> RuleBasedExtractor`):**
  - `merchant_name`, `transaction_date`, `currency`, `subtotal`, `tax`, `discount`, `total`, and `line_items` each achieved `1.0000` (`100%`, `0` failures) on the 10 synthetic receipts after fixing a Tesseract paragraph `line_num` reset bug in `app/ocr/tesseract.py`.
  - **Scope Qualification:** This `100%` result reflects clean digital rendering on the 10-receipt synthetic benchmark whose grammar matches `RuleBasedExtractor`. It **does not generalize** to wrinkled, faded, or complex multi-column physical thermal receipts.

### C. Operational Results on Cohort B (`N = 3` Unlabelled Real-World Demo Images)
| Filename | Latency | OCR Words | Uncalibrated OCR Conf | Uncalibrated Extraction Conf | Arithmetic Consistent? | Extracted Total | Ground-Truth Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `main-street-restaurant-receipt.jpeg` | `644.74 ms` | `94` | `67.10` | `0.7300` | `True` | `29.01` | **NOT EVALUATED** |
| `paper-cash-sell-receipt-vector-23876532.jpg` | `217.69 ms` | `42` | `87.98` | `0.6200` | `False` (Routed to `needs_review`) | `76.80` | **NOT EVALUATED** |
| `receipt.jpg` | `705.60 ms` | `281` | `46.35` | `0.6800` | `True` (Routed to `needs_review` `<0.70` conf) | `185.00` | **NOT EVALUATED** |

### D. Measured System Performance (`scripts/benchmark_performance.py`, 50 Seeded Receipts in Docker)
- **OpenCV Preprocessing:** `600x800` JPEG in **14.94 ms** mean (`7.51 MB` peak memory); `2400x3200` PNG in **102.30 ms** mean (`37.98 MB` peak memory); single-page PDF rasterization in **80.92 ms** mean (`38.05 MB` peak memory).
- **Authenticated API & PostgreSQL CTE Aggregations (50 Receipts):** All 9 analytics, paginated receipt list, and CSV/JSON export endpoints respond in **40.04 ms – 47.40 ms** mean latency (`p50`: `39.62 ms – 46.21 ms`).

---

## 8. Security Architecture

Full threat model and controls are documented in [`docs/SECURITY.md`](docs/SECURITY.md):
- **Authentication & Production Guards:** `bcrypt` salted hashing, HS256 JWT verification, per-IP sliding-window auth rate limiting (`429 Too Many Requests`), and startup validation that refuses to boot in `ENVIRONMENT=production` with default secrets or `DEBUG=True`.
- **Multi-Tenant Authorization:** Every receipt, review, duplicate scan, analytics query, and export filters on `Receipt.user_id == current_user.id`.
- **Upload & Storage Hardening:** Magic-byte signature checks, 15 MB size ceiling, 50 MP decompression-bomb guard, 10-page unencrypted PDF ceiling, UUID disk paths, and `Path.is_relative_to()` path-traversal containment.
- **Export & Transport Hardening:** CWE-1236 CSV formula-injection neutralization (`sanitize_csv_text`), defensive HTTP security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`), and non-root Docker execution (`appuser`, UID `10001`).

---

## 9. Project Limitations & Known Risks

1. **In-Process Rate Limiter:** Authentication rate-limiting counters reside in process memory per Uvicorn worker; multi-node production deployments should enforce rate limiting at an upstream reverse proxy or API gateway.
2. **Stateless JWT Revocation:** Logged-out JWTs remain valid until expiry (`ACCESS_TOKEN_EXPIRE_MINUTES`) unless the user account is deactivated (`is_active=False`).
3. **`localStorage` Token Copy:** Storing the JWT in `localStorage` for SPA `Authorization: Bearer` headers alongside the `HttpOnly` cookie introduces token exposure risk if an XSS vulnerability is introduced.
4. **Upstream TLS Termination Required:** Containers serve HTTP internally; production deployments must terminate HTTPS at an upstream reverse proxy (Nginx, Caddy, or cloud load balancer).
5. **Synthetic Benchmark Corpus Size:** Cohort A evaluates 10 synthetic digital receipts; empirical accuracy on physical thermal receipts requires evaluation against a large human-annotated corpus (e.g., SROIE or CORD).
6. **Uncalibrated Heuristic Confidence:** Confidence scores (`ConfidenceEvaluator`) are operational routing heuristics (`< 0.70` routes to `needs_review`), not calibrated statistical probabilities.
7. **No Live FX Conversion:** Multi-currency analytics intentionally isolate totals per ISO currency code rather than converting currencies with live exchange rates.

---

## 10. Upstream Attribution & License

ReceiptIQ is an independently architected full-stack platform that preserves full attribution and MIT License compliance for concepts and demo images adapted from the upstream reference repository [`bhimrazy/receipt-ocr`](https://github.com/bhimrazy/receipt-ocr) (Copyright (c) 2025 Bhimraj Yadav). See [`docs/UPSTREAM_ATTRIBUTION.md`](docs/UPSTREAM_ATTRIBUTION.md) for the complete breakdown of adapted vs. original components and the MIT license notice.

---

## 11. Documentation & Diagrams Navigation

| Document / Asset | Path | Description |
| :--- | :--- | :--- |
| **Engineering Case Study** | [`docs/CASE_STUDY.md`](docs/CASE_STUDY.md) | 17-section deep dive into architecture, challenges resolved, benchmarks, and trade-offs. |
| **System Architecture** | [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Component responsibilities, database schema, and end-to-end processing data flow. |
| **Security & Threat Model** | [`docs/SECURITY.md`](docs/SECURITY.md) | Security controls matrix, IDOR/duplicate-oracle/CSV-injection mitigations, and remaining risks. |
| **Evaluation & Benchmarks** | [`docs/EVALUATION.md`](docs/EVALUATION.md) | Dataset provenance, CER/WER & field F1 results, Cohort B measurements, and reproduction commands. |
| **Deployment & Operations** | [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) | Production configuration, `docker-compose.prod.yml`, migrations, backups, and readiness probes. |
| **Technical Decisions (ADRs)** | [`docs/TECHNICAL_DECISIONS.md`](docs/TECHNICAL_DECISIONS.md) | Architecture Decision Records ADR 001 through ADR 009. |
| **Upstream Attribution** | [`docs/UPSTREAM_ATTRIBUTION.md`](docs/UPSTREAM_ATTRIBUTION.md) | MIT License notice and comparison with `bhimrazy/receipt-ocr`. |
| **Resume & Portfolio Copy** | [`docs/RESUME_PROJECT.md`](docs/RESUME_PROJECT.md) | Recruiter-ready resume bullets, portfolio blurb, and skills taxonomy. |
| **Interview Preparation** | [`docs/INTERVIEW_PREPARATION.md`](docs/INTERVIEW_PREPARATION.md) | 46 technical interview questions and implementation-grounded answers across 14 domains. |
| **System Architecture Diagram** | [`docs/diagrams/system_architecture.mmd`](docs/diagrams/system_architecture.mmd) | Editable Mermaid source for the full-stack architecture. |
| **Processing Workflow Diagram** | [`docs/diagrams/receipt_processing_workflow.mmd`](docs/diagrams/receipt_processing_workflow.mmd) | Editable Mermaid source for ingestion, OCR, extraction, review, and approval branches. |
| **Database ER Diagram** | [`docs/diagrams/database_er_diagram.mmd`](docs/diagrams/database_er_diagram.mmd) | Editable Mermaid source for all 10 PostgreSQL tables and relationships. |
| **Auth & Isolation Diagram** | [`docs/diagrams/auth_and_tenant_isolation.mmd`](docs/diagrams/auth_and_tenant_isolation.mmd) | Editable Mermaid sequence diagram for JWT auth and cross-tenant isolation. |
