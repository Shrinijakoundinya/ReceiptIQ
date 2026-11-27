# ReceiptIQ — Technical Interview Preparation Guide (46 Questions & Answers)

This guide contains **46 technical interview questions and implementation-grounded answers** organized across 14 engineering domains for discussing ReceiptIQ with backend, AI/ML, full-stack, and security interviewers.

---

## 1. Product and System Architecture

### Q1. What problem does ReceiptIQ solve compared to a basic OCR wrapper?
**Answer:** A basic OCR wrapper outputs unstructured text or unverified LLM JSON, which frequently contains arithmetic errors, mixed currencies, or hallucinated totals. ReceiptIQ implements the full financial compliance lifecycle: defensive file ingestion, OpenCV preprocessing, word-level Tesseract 5 OCR, hybrid LLM/rule-based extraction, deterministic `Decimal` reconciliation ($\text{Subtotal} + \text{Tax} - \text{Discount} + \text{Tip} = \text{Total}$), versioned human corrections with an immutable audit trail, tenant-isolated duplicate detection, and multi-currency PostgreSQL analytics.

### Q2. Why did you choose a modular monolith over microservices?
**Answer:** All stages of the receipt lifecycle (`uploaded` → `processing` → `completed`/`needs_review` → `approved`/`rejected`) operate on a tightly coupled relational domain model (`Receipt`, `OCRResultModel`, `ReceiptExtraction`, `ReceiptCorrection`, `ReceiptAuditLog`). A modular monolith inside FastAPI provides clean service boundaries (`StorageService`, `ExtractionService`, `ReviewService`, `DuplicateDetectionService`, `AnalyticsService`, `ExportService`) and ACID database transactions without network serialization overhead, distributed tracing complexity, or premature infrastructure sprawl.

### Q3. Why did you avoid introducing Redis or Celery in this architecture?
**Answer:** End-to-end OpenCV preprocessing plus Tesseract 5 OCR completes in ~150–700 ms per receipt, and rule-based extraction completes in <5 ms. Executing these stages synchronously via explicit REST transitions (`POST /process`, `POST /extract`) keeps the local and Docker deployment self-contained (3 containers: DB, backend, frontend) while still recording `ProcessingJob` rows and status states so an asynchronous task queue can be attached later if batch concurrency demands it.

---

## 2. Python and FastAPI

### Q4. How is dependency injection structured in the FastAPI backend?
**Answer:** FastAPI's `Depends()` is used for two core cross-cutting concerns:
1. `get_db()` (`app/core/database.py`): An async generator yielding a scoped SQLAlchemy `AsyncSession` per request and ensuring `await session.close()` on exit.
2. `get_current_user()` (`app/api/deps.py`): Extracts the JWT from either the `Authorization: Bearer` header or the `receiptiq_access_token` `HttpOnly` cookie, verifies the HS256 signature and expiry, queries the `User` row in PostgreSQL, and verifies `user.is_active == True`.

### Q5. How did you diagnose and fix the Windows `TestClient` async event-loop hang during Phase 5?
**Answer:** When running `pytest` on Windows inside a network-restricted sandbox, execution hung on the first test. Running `pytest -o faulthandler_timeout=10` captured the thread traceback showing Starlette's `TestClient.__enter__` spawning an `anyio` `BlockingPortal` thread whose Windows `ProactorEventLoop._make_self_pipe()` called `socket.socketpair()`. On Windows, `socketpair()` binds and connects a loopback TCP socket (`127.0.0.1`), which blocked indefinitely in `socket.accept()` under sandbox loopback restrictions. We added `faulthandler_timeout = 30` to `pyproject.toml`, added bounded `connect_args={"timeout": 5, "command_timeout": 15}` to `create_async_engine`, and executed integration suites with loopback/container connectivity enabled.

### Q6. How does FastAPI handle custom domain exceptions and application shutdown?
**Answer:** Custom domain exceptions inherit from `ReceiptIQException` (`FileTooLargeError` -> 413, `UnsupportedMediaTypeError` -> 415, `FileValidationError` / `ProcessingError` -> 422, `ResourceNotFoundError` -> 404) and are formatted uniformly by `@app.exception_handler(ReceiptIQException)` in `app/main.py`. Application startup and shutdown use an `@asynccontextmanager` `lifespan` function that calls `await async_engine.dispose()` on shutdown.

---

## 3. PostgreSQL and SQLAlchemy 2.0

### Q7. Why does `app/core/database.py` use `NullPool` with `asyncpg`?
**Answer:** In `asyncpg`, each pooled database connection is bound to the specific Python `asyncio` event loop on which it was created. When Starlette's `TestClient` executes multiple requests across per-request `BlockingPortal` event loops, reusing a pooled connection from a closed event loop raises `RuntimeError: Task got Future attached to a different loop`. Configuring `poolclass=NullPool` ensures clean connection lifecycle management across event loops.

### Q8. Why does the backend use both `asyncpg` and `psycopg2-binary`?
**Answer:** `postgresql+asyncpg://` powers all runtime asynchronous FastAPI queries, while `postgresql+psycopg2://` (`settings.SYNC_DATABASE_URI`) is used by Alembic migrations (`migrations/env.py`) and the 1-second synchronous connection probe in `/api/v1/health` and `/api/v1/ready`.

### Q9. What caused the `MissingGreenlet` error during Phase 4, and how was it resolved?
**Answer:** In SQLAlchemy 2.0 async sessions, accessing an unloaded relationship attribute (such as `receipt.files`) during synchronous Pydantic `ReceiptResponse.model_validate(receipt)` serialization attempts an implicit lazy-load query, raising `MissingGreenlet: greenlet_spawn has not been called`. We resolved it by eagerly loading relationships with `.options(selectinload(Receipt.files))` on all queries that serialize `ReceiptResponse`.

### Q10. Why did an Alembic migration fail with `StringDataRightTruncation` in Phase 4?
**Answer:** Alembic's default `alembic_version` table defines `version_num` as `VARCHAR(32)`. A revision ID longer than 32 characters (`0004_human_review_and_expense_management`, 40 chars) failed on insert in PostgreSQL. Shortening the revision ID to `0004_review_and_expenses` (24 chars) fixed the migration cleanly.

---

## 4. OCR and Image Preprocessing

### Q11. Walk through the stages of `ImagePreprocessor.process()` in `app/processors/image.py`.
**Answer:**
1. **PDF Rasterization:** If `mime_type == "application/pdf"`, `pypdfium2` renders page 1 at 200 DPI (`scale=2.77`).
2. **Decoding:** Decodes image bytes into an OpenCV BGR array.
3. **Orientation Check:** Detects extreme horizontal aspect ratios (`width > height * 1.6`).
4. **Bounded Resizing:** Downscales images larger than `max_dimension = 2200px` using `cv2.INTER_AREA` while preserving aspect ratio.
5. **Grayscale Conversion:** `cv2.cvtColor(..., cv2.COLOR_BGR2GRAY)`.
6. **Denoising:** Applies Gaussian blur (`3x3`) or bilateral filtering.
7. **Contrast Enhancement:** Applies CLAHE (`clipLimit=2.0, tileGridSize=(8,8)`).
8. **Deskewing:** Estimates text block skew angle via `cv2.minAreaRect` on inverted threshold coordinates and rotates when $0.5^\circ < |\theta| < 15^\circ$.
9. **Adaptive Thresholding:** Optional Gaussian adaptive thresholding.
10. **Safe Fallback:** Wrapped in a defensive `try/except` that falls back to the original decoded image if any OpenCV stage fails.

### Q12. Why did you make four-corner contour perspective warping optional rather than mandatory?
**Answer:** In the upstream `bhimrazy/receipt-ocr` project, OpenCV preprocessing raises ` Exception("Could not find receipt outline")` whenever `cv2.approxPolyDP` fails to find a clean 4-vertex polygon—which happens frequently on frameless receipts, cropped screenshots, or PDFs. Making perspective contour detection non-mandatory guarantees the pipeline never aborts on valid borderless receipts.

### Q13. Why use `pytesseract.image_to_data` instead of `pytesseract.image_to_string`?
**Answer:** `image_to_string` returns only flat text and discards spatial coordinates and character confidence. `image_to_data(..., output_type=Output.DICT)` returns word-level bounding boxes (`left`, `top`, `width`, `height`), token confidence (`0–100`), and structural hierarchy (`page_num`, `block_num`, `par_num`, `line_num`), which are persisted in `ocr_results.words_json` and passed to the extraction and confidence engines.

### Q14. What bug did the Phase 7 evaluation uncover in `TesseractOCREngine.extract()`, and how did you fix it?
**Answer:** Initially, `TesseractOCREngine.extract()` inserted a newline `\n` whenever `line_num != last_line_num`. However, in Tesseract's layout hierarchy, `line_num` resets to `1` at the start of every new paragraph (`par_num`) or block (`block_num`). When `Subtotal: 10.00` was line 1 of paragraph 4 and `Tax: 0.80` was line 1 of paragraph 5, both had `line_num == 1`, so they were concatenated onto the same line (`Subtotal: 10.00 Tax: 0.80`), causing `RuleBasedExtractor` to miss the `Tax:` line 10/10 times. Changing the grouping key to the composite tuple `(page_num, block_num, par_num, line_num)` restored all newline boundaries and increased end-to-end synthetic `tax` accuracy from `0.0000` to `1.0000`.

---

## 5. AI Extraction and Fallback Design

### Q15. How does the provider-independent extraction architecture work?
**Answer:** `BaseReceiptExtractor` (`app/extractors/base.py`) defines `async def extract(ocr_text, word_boxes, metadata) -> ExtractedReceiptData`. `get_extractor()` (`app/extractors/factory.py`) selects `OpenAIExtractor`, `RuleBasedExtractor`, or `MockLLMExtractor` based on `settings.EXTRACTION_PROVIDER` or per-request query override.

### Q16. Under what conditions does `ExtractionService` trigger the deterministic fallback?
**Answer:** In `ExtractionService.extract_receipt()` (`app/services/extraction.py`), if the primary LLM extractor is unconfigured (e.g., no `OPENAI_API_KEY` in `auto` mode) or raises an `ExtractionError` (HTTP error, timeout, rate limit, or malformed JSON output), the service catches the error, logs a warning, executes `RuleBasedExtractor`, sets `is_fallback = True`, and persists the extraction without failing the request.

### Q17. How do you prevent the extractor from fabricating missing fields?
**Answer:** Both the LLM system prompt (`app/extractors/prompts.py`) and `RuleBasedExtractor` initialize optional fields (`address`, `phone`, `tax_id`, `date`, `time`, `receipt_number`, `payment_method`, `subtotal`, `tax`, `discount`, `tip`, `unit_price`) to `None` (`null` in JSON) unless explicitly present in the OCR text, and `ConfidenceEvaluator` verifies whether extracted string values appear as literal substrings in `ocr_text`.

---

## 6. Pydantic v2 and Data Validation

### Q18. How did you validate email addresses in Pydantic v2 without adding external `email-validator` dependencies?
**Answer:** Pydantic's `EmailStr` requires the external `email-validator` package (`pydantic[email]`). To avoid unnecessary dependencies while keeping strict validation, `UserRegisterRequest` and `UserLoginRequest` (`app/schemas/user.py`) use a `@field_validator("email")` that strips and lowercases the input and validates it against `^[^@\s]+@[^@\s]+\.[^@\s]+$`, returning HTTP `422` on malformed addresses.

### Q19. How does `Settings` enforce production configuration safety at startup?
**Answer:** `Settings` in `app/core/config.py` defines a Pydantic v2 `@model_validator(mode="after")` (`enforce_production_security_invariants`) that checks `if self.ENVIRONMENT.lower() == "production"` and raises a `ValueError` if `DEBUG` is `True`, if `SECRET_KEY` equals the development default or has length $<32$, or if `POSTGRES_PASSWORD` equals the development default.

---

## 7. Decimal Financial Calculations

### Q20. Why is floating-point arithmetic (`float`) forbidden for money in ReceiptIQ?
**Answer:** In IEEE 754 binary floating-point representation, base-10 fractions like `0.1` and `0.2` cannot be represented exactly (`0.1 + 0.2 == 0.30000000000000004`). Over hundreds of line items or category aggregations, float rounding errors accumulate and cause false discrepancy alerts or penny drift in exports. ReceiptIQ uses Python `Decimal` quantized with `ROUND_HALF_UP` to `0.01` and PostgreSQL `NUMERIC(12, 2)`.

### Q21. How does `FinancialValidator` reconcile receipt math?
**Answer:** `FinancialValidator.validate()` checks three invariants using `Decimal`:
1. **Header Reconciliation:** $\text{Computed Total} = \text{Subtotal} + \text{Tax} - \text{Discount} + \text{Tip}$ (when at least one component is non-null). If $|\text{Computed Total} - \text{Total}| > 0.02$, it records a critical issue and sets `arithmetic_consistent = False`.
2. **Line-Item Sum Reconciliation:** Sums `item.line_total` for all line items and compares against `Subtotal` (or `Total` if `Subtotal` is null) within $\pm 0.02$.
3. **Line-Item Internal Math:** Checks $|\text{Quantity} \times \text{Unit Price} - \text{Line Total}| \le 0.02$ per line item.

### Q22. Why is a $\pm 0.02$ tolerance used in `FinancialValidator`?
**Answer:** Retail POS systems frequently calculate percentage sales tax per item before rounding to cents, which can produce a $\pm \$0.01$ or $\pm \$0.02$ rounding difference between summed line totals and the printed receipt total.

---

## 8. JWT and Authentication

### Q23. How are passwords hashed and verified in ReceiptIQ?
**Answer:** `app/core/security.py` uses `bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())` and `bcrypt.checkpw(...)`. Each password gets a unique random salt embedded in the resulting bcrypt hash string, and `UserResponse` omits `hashed_password` so password hashes can never be returned by any API endpoint.

### Q24. How are JWTs structured and validated?
**Answer:** `create_access_token()` signs an HS256 JWT containing `sub` (the user's UUID string), `iat` (issued-at UTC epoch), `exp` (expiry UTC epoch based on `ACCESS_TOKEN_EXPIRE_MINUTES`), and `type: "access"`. `decode_access_token()` verifies the signature and `exp` claim with `jwt.decode(..., algorithms=["HS256"])`, raising HTTP `401 Unauthorized` on expired or tampered tokens.

### Q25. What are the security trade-offs of storing JWTs in `localStorage` vs. `HttpOnly` cookies, and how does ReceiptIQ handle this?
**Answer:** `localStorage` is convenient for SPA `Authorization: Bearer` headers (`authFetch`) but is readable by JavaScript if an XSS vulnerability occurs. `HttpOnly` cookies cannot be read by JavaScript (mitigating XSS token theft) and are sent automatically on `<img src>` document previews, but require `SameSite=Lax`/`Strict` or CSRF tokens for cross-site state-changing requests. ReceiptIQ supports both mechanisms (`get_current_user` checks Bearer first, then `receiptiq_access_token` cookie with `HttpOnly=True, SameSite=Lax, Secure=is_prod`). In a hardened enterprise evolution, we would remove `localStorage` persistence and keep short-lived access tokens strictly in React memory paired with an `HttpOnly` refresh token cookie.

### Q26. How would you improve JWT revocation on logout?
**Answer:** Currently, `/api/v1/auth/logout` deletes the `HttpOnly` cookie and clears `localStorage`, while `get_current_user` verifies `user.is_active` in PostgreSQL on every request (allowing immediate account-level revocation). To support per-token revocation before expiry, we would add a `jti` (JWT ID) or `token_version` column on `users` (or a revoked-token table) checked in `get_current_user`.

---

## 9. Multi-Tenant Authorization

### Q27. How is tenant isolation enforced across receipt endpoints?
**Answer:** Every single receipt endpoint injects `current_user: User = Depends(get_current_user)` and scopes all database `SELECT`, `UPDATE`, and join statements with `Receipt.user_id == current_user.id`. There are no unauthenticated or unscoped receipt queries anywhere in the codebase.

### Q28. Why do cross-tenant access attempts return HTTP `404 Not Found` instead of `403 Forbidden`?
**Answer:** Returning `403 Forbidden` when Tenant B requests `/api/v1/receipts/{Tenant_A_UUID}` confirms to Tenant B that `{Tenant_A_UUID}` exists in the database. Querying `WHERE Receipt.id == receipt_id AND Receipt.user_id == current_user.id` and returning `404 Not Found` when no row matches prevents resource existence enumeration.

### Q29. What is a cross-tenant duplicate-detection oracle, and how did you prevent it?
**Answer:** If duplicate detection scanned file hashes (`file_hash_sha256` or `perceptual_hash`) globally across all users, an attacker could upload a known invoice and query `/api/v1/receipts/{id}/duplicates` to discover whether another company/tenant had uploaded that invoice (and read its conflicting receipt ID or merchant name). `DuplicateDetectionService.find_duplicates()` (`app/services/duplicates.py`) joins `ReceiptFile.receipt` and filters `Receipt.user_id == owner_id` across all three duplicate checks (SHA-256, dHash, and metadata).

---

## 10. Security and File Handling

### Q30. How does `StorageService` validate uploaded files without trusting client metadata?
**Answer:** `StorageService.validate_and_detect_type()` ignores the client's `Content-Type` header and filename extension. Instead, it inspects the raw byte prefix against canonical magic-byte signatures (`\xFF\xD8\xFF` for JPEG, `\x89PNG\r\n\x1a\n` for PNG, `%PDF-` for PDF). Next, `validate_content_integrity()` performs a two-pass Pillow `img.verify()` and dimension check ($\le 10000 \times 10000$ px, $\le 50$ MP) or `pypdf.PdfReader` check (unencrypted, $1 \le \text{pages} \le 10$).

### Q31. How is path traversal prevented during file upload and file download?
**Answer:**
1. **On Upload:** Client filenames are sanitized via `Path(filename).name` and regex `[^a-zA-Z0-9_\-\.]` -> `_` for display metadata only; the actual file on disk is named `<uuid4().hex>.<verified_ext>` inside `<STORAGE_DIR>/<receipt_uuid>/`.
2. **On Read/Download:** `StorageService.read_file()` resolves both `base_resolved = self.base_path.resolve()` and `target_resolved = Path(storage_path).resolve()` and verifies `target_resolved.is_relative_to(base_resolved)` before reading bytes.

### Q32. What is CSV Formula Injection (CWE-1236), and how does `ExportService` prevent it?
**Answer:** When a CSV cell begins with `=`, `+`, `-`, `@`, `\t`, or `\r`, spreadsheet applications (Excel, Google Sheets, LibreOffice Calc) interpret the cell as an executable formula or DDE command (e.g., `=CMD|' /C calc'!A0`). `sanitize_csv_text()` in `app/services/exports.py` checks every untrusted text column (`merchant_name`, `merchant_address`, `category`, `receipt_number`, `payment_method`, `original_filename`) and prefixes any string starting with those characters (including after leading whitespace) with a single quote `'`.

### Q33. How does the authentication rate limiter work, and what are its limitations?
**Answer:** `check_auth_rate_limit()` in `app/api/v1/auth.py` maintains a per-IP `deque` of monotonic timestamps over a 60-second sliding window, returning HTTP `429 Too Many Requests` when attempts reach `settings.AUTH_RATE_LIMIT_PER_MINUTE`. Because it uses in-process memory, counters are per-Uvicorn worker; horizontal deployments should add an upstream reverse-proxy or API gateway rate limiter.

---

## 11. Analytics and Performance

### Q34. How do you ensure human corrections are reflected in analytics without double-counting receipts?
**Answer:** A receipt can have multiple versioned rows in `receipt_corrections` (`version = 1, 2, 3`). A naive `LEFT JOIN receipt_corrections` would multiply the receipt row by 3 and triple-count its total! Instead, `AnalyticsService._latest_correction_cte()` defines a PostgreSQL `SELECT DISTINCT ON (receipt_id) ... ORDER BY receipt_id, version DESC` CTE (`latest_corrections`). Because `DISTINCT ON (receipt_id)` returns at most one row per receipt (the highest version), left-joining it to `receipts` guarantees zero fan-out and single-pass SQL aggregation via `COALESCE(latest_corrections.total, receipts.total_amount, 0.00)`.

### Q35. How does ReceiptIQ handle multiple currencies in analytics and exports?
**Answer:** Different currencies (`USD`, `EUR`, `NPR`, etc.) are never summed together. Every analytics query groups by `UPPER(COALESCE(latest_corrections.currency, receipts.currency, 'USD'))`. Responses include a `by_currency` collection with isolated totals per currency alongside top-level fields for the active `primary_currency`.

### Q36. How does `/api/v1/analytics/monthly-spending` handle months with zero spending?
**Answer:** `AnalyticsService.get_monthly_spending()` generates a contiguous calendar month sequence (`YYYY-MM`) from `start_month` to `end_month` in Python, executes a single `GROUP BY currency, to_char(effective_date, 'YYYY-MM')` SQL query in PostgreSQL, and merges the SQL map against the contiguous month list—populating `total_amount = Decimal("0.00")` and `receipt_count = 0` for any month with no approved receipts.

### Q37. What are the measured API and preprocessing latencies of the system?
**Answer:** Benchmarked inside Docker (`benchmark_performance.py`) with 50 seeded receipts across 6 categories and 2 currencies:
- All 9 analytics, paginated listing, and CSV/JSON export endpoints respond with a mean latency of **40.04 ms – 47.40 ms** (`p50`: `39.62 ms – 46.21 ms`).
- OpenCV preprocessing completes in **14.94 ms** (mean) for a `600x800` JPEG (`7.5 MB` peak memory), **102.30 ms** for a `2400x3200` PNG (`38.0 MB` peak memory), and **80.92 ms** for single-page PDF rasterization (`38.0 MB` peak memory).

---

## 12. Docker, CI/CD and Deployment

### Q38. How does the production Docker configuration (`docker-compose.prod.yml`) differ from development?
**Answer:**
1. Binds PostgreSQL port `5435` strictly to `127.0.0.1` instead of `0.0.0.0`.
2. Requires explicit `${SECRET_KEY:?...}` and `${POSTGRES_PASSWORD:?...}` environment variables without insecure fallbacks.
3. Sets `ENVIRONMENT=production` and `DEBUG=false` (which triggers startup secret validation, enables `Secure` cookies, and disables `/docs` and `/openapi.json`).
4. Runs `alembic upgrade head` automatically before launching multi-worker `uvicorn --workers 2 --no-access-log` as non-root user `appuser` (UID `10001`).

### Q39. What is the difference between `/api/v1/health` and `/api/v1/ready`?
**Answer:** `/api/v1/health` is a liveness/status endpoint that always returns HTTP `200 OK` with `"status": "healthy"` or `"degraded"`. `/api/v1/ready` is a readiness probe used by container orchestrators and `docker-compose.yml` healthchecks that executes `SELECT 1` against PostgreSQL with a 1-second timeout and returns HTTP `503 Service Unavailable` if the database is not ready.

### Q40. What checks are enforced in the GitHub Actions CI pipeline (`.github/workflows/ci.yml`)?
**Answer:** Three jobs run on every push and pull request to `main`:
1. `secret-scan`: Verifies `.env` is not tracked in Git and scans source files for accidental `sk-...` API keys.
2. `backend-test`: Starts a `postgres:16-alpine` service container with health checks, installs `tesseract-ocr` and OpenCV system libraries, installs pinned Python 3.11 dependencies, validates `alembic upgrade head`, and runs all 73 `pytest` tests offline.
3. `frontend-build`: Installs Node.js 20 dependencies and runs `npm run build` (`tsc && vite build`).

---

## 13. Benchmarking and Research Methodology

### Q41. How are Character Error Rate (CER) and Word Error Rate (WER) calculated in `evaluate_pipeline.py`?
**Answer:** Both use dynamic-programming Levenshtein edit distance (`levenshtein_distance(seq1, seq2)`):
- **CER** computes the edit distance between whitespace-normalized lowercase character strings divided by the reference character length (`0.0030` / `0.30%` on Cohort A).
- **WER** computes the edit distance between whitespace-tokenized lowercase word lists divided by the reference word count (`0.0313` / `3.13%` on Cohort A).

### Q42. Why is it scientifically invalid to claim that the `100%` extraction accuracy on Cohort A applies to real-world receipts?
**Answer:** Cohort A consists of 10 digitally rendered synthetic receipts (`800x1000` PNGs with clean 24px typography) whose layout grammar matches `RuleBasedExtractor`'s regular expressions. Real-world physical receipts have thermal fading, perspective distortion, crumpled folds, and diverse vendor layouts. Furthermore, the 3 real-world images in Cohort B lack verified human ground-truth labels, so their accuracy is honestly reported as `NOT EVALUATED`.

### Q43. Why shouldn't heuristic confidence scores be described as calibrated probabilities?
**Answer:** A score is statistically calibrated only if, among all predictions assigned confidence $p$ (e.g., `0.80`), empirically $80\%$ are correct on a held-out evaluation distribution (measured via Expected Calibration Error / reliability diagrams). ReceiptIQ's `ConfidenceEvaluator` computes a weighted linear combination of OCR confidence (`35%`), field completeness/grounding (`35%`), and arithmetic consistency (`30%`)—which is an interpretable operational routing heuristic, not an empirically calibrated probability distribution.

---

## 14. Technical Trade-Offs and Future Improvements

### Q44. How does the 3-tier duplicate detection algorithm work, and why is it non-destructive?
**Answer:** `DuplicateDetectionService.find_duplicates()` checks three signals within the user's receipts:
1. **Exact File Match (`EXACT_FILE`, score `1.0`):** Exact `file_hash_sha256` match on `ReceiptFile`.
2. **Perceptual Image Similarity (`PERCEPTUAL_SIMILARITY`, score $1 - d/64$):** 64-bit difference hash (`compute_dhash`, comparing adjacent horizontal pixel intensities on a $9 \times 8$ Lanczos-downsampled grayscale image) with bitwise Hamming distance $d \le 10$ (`similarity >= 0.84`).
3. **Transaction Metadata Match (`METADATA_MATCH`, score `0.85–0.90`):** Matching `total_amount` + `transaction_date` (and `merchant_name`).
It is non-destructive (surfacing warnings in the review UI rather than auto-deleting uploads) because two distinct legitimate purchases (e.g., two identical \$4.50 coffee purchases on the same day) can share identical metadata.

### Q45. How would you scale ReceiptIQ to handle 100,000+ receipt uploads per hour?
**Answer:**
1. **Object Storage:** Replace the local Docker volume in `StorageService` with S3/GCS bucket storage using pre-signed upload/download URLs.
2. **Asynchronous Worker Queue:** Decouple `POST /process` and `POST /extract` into background workers (Celery/Dramatiq or Kafka consumers) updating `ProcessingJob` state and pushing WebSocket/SSE status events to the React client.
3. **Database Scaling:** Replace `NullPool` with `PgBouncer` transaction pooling in front of PostgreSQL, partition `receipts` and `receipt_audit_logs` by tenant/date, and add a composite index on `(user_id, status, transaction_date)` for multi-million-row analytics queries.

### Q46. What is the relationship between ReceiptIQ and the upstream reference repository `bhimrazy/receipt-ocr`?
**Answer:** During Phase 0, we audited `bhimrazy/receipt-ocr` (MIT License, by Bhimraj Yadav), which provided an educational CLI/package with two disconnected utilities (`tesseract_ocr` and `receipt_ocr`) and no database, financial validation, review workflow, authentication, or analytics. ReceiptIQ was architected independently as a full-stack multi-tenant platform, while preserving full MIT attribution in `docs/UPSTREAM_ATTRIBUTION.md` for adapted concepts (aspect-preserving Lanczos image resizing, four-point perspective transform principles, and the 3 unlabelled Cohort B demo images).
