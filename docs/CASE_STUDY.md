# ReceiptIQ — Engineering Case Study

## 1. Problem Statement

Extracting structured financial data from receipt images and PDFs is a deceptive engineering problem. Superficial demonstrations typically pass an image directly to an OCR library or an LLM API and display the returned text without verification. In production financial systems, that approach fails for four reasons:

1. **Unverified Arithmetic & Hallucination:** Both OCR engines and generative LLMs frequently misread decimal separators, drop tax lines, or fabricate totals that do not equal $\text{Subtotal} + \text{Tax} - \text{Discount} + \text{Tip}$.
2. **External API Fragility:** Relying exclusively on a commercial multimodal LLM introduces availability risk (HTTP 429 rate limits, provider outages, latency spikes) and prevents deterministic offline CI/CD testing.
3. **Lack of Human-in-the-Loop Auditability:** Accounting and expense workflows require versioned human corrections, immutable field-level audit trails, and strict blocking of approvals when mathematical discrepancies remain unresolved.
4. **Multi-Tenant Privacy & Financial Integrity:** Multi-user expense systems must prevent cross-tenant data leakage (including side-channel leakage through duplicate-receipt detection), avoid IEEE 754 floating-point rounding drift, and never sum distinct currencies (`USD`, `EUR`, etc.) into a single distorted total.

---

## 2. Product Vision

**ReceiptIQ** was engineered as a self-contained, multi-tenant receipt intelligence and expense management platform. It bridges computer-vision preprocessing, word-level Tesseract 5 OCR, provider-independent structured extraction with deterministic fallback, `Decimal`-safe mathematical reconciliation, human review with immutable audit logs, and real-time PostgreSQL financial analytics.

---

## 3. Requirements and Constraints

- **Financial Precision:** Use Python `decimal.Decimal` and PostgreSQL `NUMERIC(12, 2)` exclusively across extraction, validation, human corrections, analytics, and exports.
- **Offline & CI Reproducibility:** The entire test suite (73 integration and unit tests) and evaluation pipeline must execute deterministically without paid external API keys.
- **Pragmatic Architecture:** Deliver a cohesive modular monolith using FastAPI, SQLAlchemy 2.0 (`asyncpg`), PostgreSQL 16, and React 18 + TypeScript + Tailwind CSS, deliberately avoiding premature infrastructure complexity (no Redis, Celery, or microservices).
- **Intellectual Property & Attribution:** Maintain clean-room architectural independence while preserving full MIT License attribution to the reference project [`bhimrazy/receipt-ocr`](https://github.com/bhimrazy/receipt-ocr) (documented in [docs/UPSTREAM_ATTRIBUTION.md](UPSTREAM_ATTRIBUTION.md)).

---

## 4. Architecture Selection and Rationale

ReceiptIQ adopts a **Modular Monolith** architecture deployed via three Docker Compose services (`receiptiq-db`, `receiptiq-backend`, `receiptiq-frontend`):

- **Why a Modular Monolith over Microservices?** Receipt ingestion, OCR, extraction, validation, human review, and analytics share transactional boundaries on the core `Receipt` lifecycle state machine (`uploaded` → `processing` → `completed` / `needs_review` → `approved` / `rejected`). Keeping domain services (`StorageService`, `ExtractionService`, `ReviewService`, `DuplicateDetectionService`, `AnalyticsService`, `ExportService`) inside one FastAPI codebase eliminates distributed transaction complexity while maintaining strict module boundaries.
- **Why FastAPI + SQLAlchemy 2.0 (`asyncpg`) + Pydantic v2?** Pydantic v2 enforces strict input validation and `Decimal` serialization contracts; SQLAlchemy 2.0 provides type-annotated declarative models with async query execution; Alembic (`psycopg2`) provides deterministic schema migrations (`0001` through `0004`).

---

## 5. OCR Pipeline Engineering

Rather than passing raw uploaded bytes directly to Tesseract, ReceiptIQ implements a 10-stage configurable OpenCV preprocessing pipeline (`app/processors/image.py`) followed by structured word-box extraction (`app/ocr/tesseract.py`):

1. **PDF Rasterization:** Uses `pypdfium2` at 200 DPI (`scale=2.77`) to rasterize bounded PDF documents ($\le 10$ pages) without executing embedded JavaScript or shell commands.
2. **OpenCV Preprocessing:** Performs orientation checks, aspect-preserving resizing (referencing the Lanczos downsampling concept from upstream), grayscale conversion, bilateral/Gaussian noise reduction, CLAHE contrast enhancement, adaptive Gaussian thresholding, and `minAreaRect` deskewing—with an automatic safe fallback to the normalized original image if any stage encounters degenerate geometry.
3. **Word-Level Bounding Boxes (`image_to_data`):** Uses `pytesseract.image_to_data(..., output_type=Output.DICT)` rather than `image_to_string`, capturing per-word bounding coordinates (`left`, `top`, `width`, `height`), token confidence (`0–100`), and structural hierarchy (`page_num`, `block_num`, `par_num`, `line_num`).

---

## 6. AI Extraction and Fallback Strategy

ReceiptIQ decouples extraction behind `BaseReceiptExtractor` (`app/extractors/base.py`):

- **Primary Provider (`OpenAIExtractor`):** Sends raw OCR text, high-confidence word bounding boxes, and a strict JSON schema prompt to an OpenAI-compatible chat completions endpoint (`gpt-4o-mini` by default) with bounded timeouts.
- **Deterministic Fallback (`RuleBasedExtractor`):** When `OPENAI_API_KEY` is unconfigured, when `engine="rule_based"` is requested, or when an external API call fails or times out, `ExtractionService` automatically falls back to `RuleBasedExtractor` (`app/extractors/rule_based.py`). It extracts merchant header lines, ISO/US/EU dates, currency symbols (`$`, `€`, `£`, `NPR`, `INR`), financial summary fields (`Subtotal`, `Tax`, `Discount`, `Tip`, `Total`), and itemized lines (`qty x unit_price total`), flagging `is_fallback=True`.

---

## 7. Financial Validation and Decimal Arithmetic

Every extracted or human-corrected receipt passes through `FinancialValidator.validate()` (`app/validators/financial.py`):

- **Header Equation Reconciliation:** Computes $\text{Expected Total} = \text{Subtotal} + \text{Tax} - \text{Discount} + \text{Tip}$ using `Decimal` arithmetic. If $|\text{Expected Total} - \text{Extracted Total}| > 0.02$, the validator flags `arithmetic_consistent = False` and records the exact discrepancy.
- **Line-Item Summation Check:** Sums `item.line_total` across all extracted line items and verifies agreement with `Subtotal` (or `Total` when `Subtotal` is absent) within $\pm 0.02$.
- **Quantity $\times$ Unit Price Check:** Verifies each line item's internal math ($\text{Quantity} \times \text{Unit Price} \approx \text{Line Total}$).
- **Evidence-Grounded Heuristic Confidence (`ConfidenceEvaluator`):** Combines normalized OCR confidence (`35%`), field completeness and literal substring grounding in raw OCR text (`35%`), and mathematical consistency (`30%`), applying a `0.85x` multiplier when fallback extraction is used. Receipts with ` overall_confidence < 0.70` or validation issues are automatically routed to `ProcessingStatus.NEEDS_REVIEW`.

---

## 8. Human Review and Auditability

Phase 4 introduced a human-in-the-loop compliance workflow (`app/services/review.py`):

- **Preservation of Original Extraction:** Automated extraction outputs in `receipt_extractions` are never overwritten by human edits.
- **Versioned Corrections:** Every save in the review UI creates a new `ReceiptCorrection` record (`version = 1, 2, 3, ...`) storing the full corrected snapshot and `changed_fields` list.
- **Immutable Audit Trail:** Every field modification and status change appends an immutable `ReceiptAuditLog` row recording `receipt_id`, `user_id`, `action` (`FIELD_CORRECTION`, `LINE_ITEMS_UPDATED`, `CATEGORY_CHANGED`, `APPROVE`, `REJECT`), `field_name`, `old_value`, `new_value`, and `created_at`.
- **Approval Gate:** `ReviewService.approve_receipt()` re-verifies the receipt summary and raises a `422 ProcessingError` if `validation.is_valid` is `False`, `total <= 0.00`, or any validation issue remains unresolved.

---

## 9. Authentication and Tenant Isolation

Phase 5 replaced the initial development tenant placeholder with end-to-end multi-tenant security:

- **Authentication:** `bcrypt` password hashing (`app/core/security.py`) and HS256 JWT tokens accepted via `Authorization: Bearer <token>` or `HttpOnly` cookie `receiptiq_access_token`.
- **Strict Query Scoping:** Every query and mutation across `/api/v1/receipts`, `/api/v1/analytics`, and `/api/v1/exports` filters on `Receipt.user_id == current_user.id`. Cross-tenant access attempts return `404 Not Found` so attackers cannot distinguish nonexistent UUIDs from another tenant's UUIDs.
- **Duplicate Detection Privacy Boundary:** `DuplicateDetectionService.find_duplicates()` scopes SHA-256, 64-bit perceptual dHash (Hamming distance $\le 10$), and metadata duplicate checks strictly to `Receipt.user_id == owner_id`, preventing cross-tenant duplicate oracle leaks.

---

## 10. Analytics and Multi-Currency Design

Phase 6 implemented real-time financial reporting (`app/services/analytics.py`) and exports (`app/services/exports.py`):

- **Single-Pass `DISTINCT ON` Latest-Correction CTE:** To ensure analytics reflect human corrections without double-counting receipts that have multiple correction revisions (`v1`, `v2`, `v3`), `AnalyticsService` uses a PostgreSQL CTE:
  ```sql
  SELECT DISTINCT ON (receipt_id) receipt_id, version, merchant_name, transaction_date, currency, total, ...
  FROM receipt_corrections
  ORDER BY receipt_id, version DESC
  ```
  Left-joining this CTE to `receipts` yields exactly one row per receipt using `COALESCE(latest_corrections.total, receipts.total_amount, 0.00)`.
- **Strict Multi-Currency Isolation:** Monetary amounts in different currencies (`USD`, `EUR`, etc.) are never summed together. Every analytics endpoint groups by uppercase ISO 4217 currency code and returns both a `by_currency` breakdown and top-level metrics for the active `primary_currency`.

---

## 11. Security Hardening

Phase 7 audited and hardened the application across five vectors:

1. **Production Configuration Guards:** `Settings.enforce_production_security_invariants` refuses to start when `ENVIRONMENT=production` if `DEBUG=True`, `SECRET_KEY` is the development default or $<32$ characters, or `POSTGRES_PASSWORD` is the default.
2. **Storage Path Traversal & Decompression Bomb Guards:** `StorageService.read_file()` enforces `target_resolved.is_relative_to(base_resolved)` and sets `Image.MAX_IMAGE_PIXELS = 50_000_000`.
3. **CSV Formula-Injection Protection (CWE-1236):** `sanitize_csv_text()` prefixes untrusted text cells starting with `=`, `+`, `-`, `@`, `\t`, or `\r` with `'`.
4. **HTTP Security Headers & Auth Rate Limiting:** `SecurityHardeningMiddleware` applies `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store`, and a `Content-Length` ceiling (`413`), while `/auth/login` and `/auth/register` enforce per-IP sliding-window rate limiting (`429`).
5. **Non-Root Container Runtime:** `apps/backend/Dockerfile` executes under non-root user `appuser` (UID `10001`).

---

## 12. Benchmark Methodology and Results

Reproducible script: `apps/backend/scripts/evaluate_pipeline.py` (detailed in [docs/EVALUATION.md](EVALUATION.md)).

- **Cohort A — Synthetic Ground-Truth Suite (`N = 10` programmatic receipts, 24px typography, separate from test fixtures):**
  - **OCR (Tesseract 5):** Mean Character Error Rate (CER) = `0.0030` (`0.30%`), Mean Word Error Rate (WER) = `0.0313` (`3.13%`), Mean Latency = `148.16 ms`, Failure Rate = `0.0%`, Mean Uncalibrated OCR Confidence = `94.65 / 100`.
  - **End-to-End Extraction (`Tesseract 5 -> RuleBasedExtractor`):** Achieved `1.0000` (`100%`) exact-match / numeric accuracy across all 8 fields (`merchant_name`, `transaction_date`, `currency`, `subtotal`, `tax`, `discount`, `total`, `line_items`) on the 10 synthetic receipts. *(Note: This 100% result applies strictly to the 10 clean synthetic receipts in Cohort A and does not generalize to noisy physical thermal receipts.)*
- **Cohort B — Upstream Unlabelled Real-World Demo Images (`N = 3` images from `bhimrazy/receipt-ocr`):**
  - Processed end-to-end in `217.69 ms – 705.60 ms` (`42 – 281` words extracted; uncalibrated OCR confidence `46.35 – 87.98`). Ground-truth CER/WER and field accuracy are explicitly marked **`NOT EVALUATED`** because no human ground-truth annotations exist for those demo files.
- **Cohort C — Commercial LLM Provider (`OpenAIExtractor`):** Marked **`NOT EVALUATED`** (offline reproducibility mode).

---

## 13. Performance Measurements

Reproducible script: `apps/backend/scripts/benchmark_performance.py` inside Docker (`receiptiq-backend` + `receiptiq-db` PostgreSQL 16) with **50 seeded receipts**:

- **Image & PDF Preprocessing (`5` iterations):**
  - Standard JPEG (`600x800`, 9.6 KB): Mean `14.94 ms`, p50 `13.42 ms`, Peak Memory `7.51 MB`.
  - High-Res PNG (`2400x3200`, 31.2 KB): Mean `102.30 ms`, p50 `97.88 ms`, Peak Memory `37.98 MB`.
  - Single-Page PDF Rasterization (`10.4 KB`): Mean `80.92 ms`, p50 `78.77 ms`, Peak Memory `38.05 MB`.
- **Authenticated API & SQL CTE Aggregations (`50` receipts, `10` iterations):**
  - `GET /api/v1/receipts?limit=20&offset=0`: Mean `45.98 ms`, p50 `46.21 ms`
  - `GET /api/v1/analytics/overview`: Mean `46.38 ms`, p50 `45.22 ms`
  - `GET /api/v1/analytics/monthly-spending`: Mean `41.94 ms`, p50 `41.74 ms`
  - `GET /api/v1/analytics/category-breakdown`: Mean `43.04 ms`, p50 `42.48 ms`
  - `GET /api/v1/analytics/top-merchants`: Mean `46.07 ms`, p50 `41.29 ms`
  - `GET /api/v1/exports/receipts.csv`: Mean `41.51 ms`, p50 `41.32 ms`
  - `GET /api/v1/exports/receipts.json`: Mean `47.40 ms`, p50 `42.48 ms`

---

## 14. Engineering Challenges Encountered & Resolved

1. **Windows `TestClient` Loopback Socket Deadlock (`socket.socketpair()`):**
   - *Symptom:* During Phase 5 testing on Windows, `pytest` hung indefinitely on the first test (`test_end_to_end_extraction_with_mock_llm`).
   - *Diagnosis:* Running `pytest -o faulthandler_timeout=10` revealed that Starlette's `TestClient` initializes an `anyio` `BlockingPortal` thread whose Windows `ProactorEventLoop._make_self_pipe()` calls `socket.socketpair()`. On Windows, `socketpair()` binds and connects a loopback TCP socket (`127.0.0.1`), which blocked indefinitely inside `socket.accept()` when invoked inside a network-restricted sandbox.
   - *Fix:* Configured `faulthandler_timeout = 30` in `pyproject.toml`, added bounded `connect_args={"timeout": 5, "command_timeout": 15}` on `create_async_engine`, and executed database-backed test suites in the loopback-enabled environment / Docker container (`73 passed in 20.14s`).
2. **Tesseract Paragraph `line_num` Reset Bug:**
   - *Symptom:* End-to-end evaluation (`Tesseract 5 -> RuleBasedExtractor`) initially showed `0.0000` accuracy on `tax` (10/10 failures) even though `RuleBasedExtractor` achieved `1.0000` on raw ground-truth text.
   - *Diagnosis:* In `pytesseract.image_to_data`, `line_num` resets to `1` inside each new paragraph (`par_num`) or block (`block_num`). Grouping tokens only by `line_num` merged adjacent single-line paragraphs (`Subtotal: 10.00` and `Tax: 0.80`) onto a single line (`Subtotal: 10.00 Tax: 0.80`), causing line-anchored regexes to skip `Tax:`.
   - *Fix:* Updated `TesseractOCREngine.extract()` (`app/ocr/tesseract.py`) to group lines by the composite tuple `(page_num, block_num, par_num, line_num)`, restoring `1.0000` end-to-end extraction accuracy on Cohort A.
3. **Alembic `alembic_version.version_num` 32-Character Truncation:**
   - *Symptom:* Phase 4 migration initially failed with `psycopg2.errors.StringDataRightTruncation: value too long for type character varying(32)`.
   - *Fix:* Standardized Alembic revision identifiers to $\le 32$ characters (`0004_review_and_expenses`).
4. **SQLAlchemy Async `MissingGreenlet` on Relationship Serialization:**
   - *Symptom:* Serializing `Receipt` to `ReceiptResponse` after `commit()` triggered lazy-load attempts on `Receipt.files` outside an active greenlet context.
   - *Fix:* Eagerly loaded `options(selectinload(Receipt.files))` on queries returning `ReceiptResponse`.

---

## 15. Technical Trade-Offs

- **Synchronous In-Request Pipeline vs. Distributed Task Queue:** OCR and extraction run on-demand via explicit REST endpoints (`POST /{id}/process`, `POST /{id}/extract`) in ~150–700 ms rather than via Celery + Redis background workers. This keeps local and Docker setup lightweight and debuggable while preserving a `ProcessingJob` table and status state machine that can be wired to an async worker queue if batch volume scales.
- **Per-Currency Isolation vs. Automated FX Conversion:** Grouping analytics strictly by ISO currency code avoids introducing stale or unverified foreign-exchange rates into accounting reports.
- **Dual JWT Delivery (Bearer Header + `HttpOnly` Cookie):** Supporting both `Authorization: Bearer` and `HttpOnly` cookies enables standard API client / Swagger / `TestClient` testing while also authenticating browser `<img>` / `<iframe>` document preview requests.

---

## 16. Known Limitations

1. **In-Memory Auth Rate Limiter:** Rate-limit state is per-worker process memory rather than shared across a cluster.
2. **Stateless JWT Lifetime:** Logged-out tokens remain cryptographically valid until expiry unless the user is deactivated (`is_active=False`).
3. **Frontend `localStorage` Token Copy:** Storing the JWT in `localStorage` for `authFetch` headers requires strict XSS hygiene.
4. **Synthetic Benchmark Scope:** Cohort A (`N=10`) evaluates clean digital typography; physical thermal receipts require empirical evaluation against a human-annotated real-world corpus.
5. **Upstream TLS Proxy Required:** Production deployments must terminate HTTPS at a reverse proxy in front of the containers.

---

## 17. Future Research and Improvement Opportunities

1. **Empirical Evaluation on Annotated Public Receipt Corpora (SROIE / CORD):** Benchmark `TesseractOCREngine + OpenAIExtractor` and `RuleBasedExtractor` against 500+ human-annotated physical thermal receipts.
2. **Coordinate-Linked Visual Bounding Box Overlay:** Render interactive SVG bounding boxes from `ocr_results.words_json` directly over the receipt image in `ReceiptImageViewer.tsx` when hovering over extracted form fields.
3. **Short-Lived Access Tokens + Database-Backed Refresh Token Rotation:** Replace 24-hour stateless access tokens with 15-minute access tokens stored exclusively in memory and revocable `HttpOnly` refresh tokens stored in PostgreSQL.
