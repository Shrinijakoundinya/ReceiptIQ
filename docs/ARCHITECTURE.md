# ReceiptIQ — System Architecture

## 1. Architectural Overview

ReceiptIQ is a multi-tenant financial document processing and expense intelligence platform engineered as a modular monorepo:

- **`apps/backend/`**: Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2.0 (`asyncpg` for async request handling, `psycopg2` for Alembic schema migrations), OpenCV (`opencv-python-headless`), Pillow, `pypdf` / `pypdfium2`, and `pytesseract` (Tesseract 5).
- **`apps/frontend/`**: React 18, TypeScript 5, Vite 5, Tailwind CSS 3, and Lucide icons.
- **Database**: PostgreSQL 16 storing financial quantities exclusively as `NUMERIC(12, 2)` mapped to Python `decimal.Decimal`.

Editable Mermaid diagram files are maintained in [`docs/diagrams/`](diagrams/):
- [`docs/diagrams/system_architecture.mmd`](diagrams/system_architecture.mmd)
- [`docs/diagrams/receipt_processing_workflow.mmd`](diagrams/receipt_processing_workflow.mmd)
- [`docs/diagrams/database_er_diagram.mmd`](diagrams/database_er_diagram.mmd)
- [`docs/diagrams/auth_and_tenant_isolation.mmd`](diagrams/auth_and_tenant_isolation.mmd)

```mermaid
flowchart LR
    Client["React 18 + TypeScript SPA"] -->|"JWT Bearer / HttpOnly Cookie"| API["FastAPI REST Layer (/api/v1)"]
    API --> Auth["Auth & Tenant Isolation (deps.py)"]
    API --> Storage["StorageService (Magic-Byte & SHA-256)"]
    API --> Preproc["OpenCV ImagePreprocessor"]
    Preproc --> OCR["Tesseract 5 / Mock OCR Engine"]
    OCR --> Extractor["AI Extractor (OpenAI / RuleBased Fallback)"]
    Extractor --> Validator["FinancialValidator & ConfidenceEvaluator"]
    API --> Review["ReviewService (Versioned Corrections & Audit)"]
    API --> Analytics["AnalyticsService & ExportService (SQL CTEs)"]
    Auth --> DB[("PostgreSQL 16")]
    Storage --> Disk[("Managed Receipt Volume")]
    OCR --> DB
    Extractor --> DB
    Review --> DB
    Analytics --> DB
```

---

## 2. Component Responsibilities

| Module | Path | Responsibility |
| :--- | :--- | :--- |
| **Security & Auth** | `app/core/security.py`, `app/api/deps.py`, `app/api/v1/auth.py` | Password hashing (`bcrypt`), HS256 JWT issuance/verification, sliding-window auth rate limiting, and `get_current_user` dependency injection. |
| **Secure Storage** | `app/services/storage.py` | Magic-byte signature inspection (JPEG, PNG, PDF), image decompression-bomb protection, dimension/page-limit enforcement, SHA-256 & 64-bit dHash computation, UUID storage naming, and path-traversal containment. |
| **Image Preprocessor** | `app/processors/image.py` | PDF rasterization (`pypdfium2`), EXIF/aspect orientation check, bounded resizing, grayscale conversion, Gaussian/bilateral denoising, CLAHE contrast enhancement, deskewing, and safe fallback. |
| **OCR Engine** | `app/ocr/tesseract.py`, `app/ocr/mock.py` | Word-level bounding box extraction via `pytesseract.image_to_data`, composite `(page, block, paragraph, line)` line reconstruction, and confidence aggregation. |
| **Extraction Engine** | `app/extractors/openai_compatible.py`, `app/extractors/rule_based.py`, `app/services/extraction.py` | Structured extraction of merchant, transaction, financial totals, and line items grounded in OCR evidence, with automatic fallback to deterministic regex parsing when offline or unconfigured. |
| **Financial Validator** | `app/validators/financial.py`, `app/validators/confidence.py` | Exact `Decimal` verification of $\text{Subtotal} + \text{Tax} - \text{Discount} + \text{Tip} = \text{Total}$ and $\sum \text{Line Items} = \text{Subtotal}$ within $\pm 0.02$ rounding tolerance, plus heuristic multi-signal confidence scoring. |
| **Review & Audit** | `app/services/review.py`, `app/services/duplicates.py`, `app/services/categorization.py` | Versioned human field corrections (`ReceiptCorrection`), immutable field-level audit trail (`ReceiptAuditLog`), approval gate blocking unresolved arithmetic discrepancies, and tenant-scoped 3-tier duplicate detection. |
| **Analytics & Exports** | `app/services/analytics.py`, `app/services/exports.py` | PostgreSQL `DISTINCT ON` CTE aggregations prioritizing the latest human correction version, strict per-currency isolation, and CSV/JSON exports with CWE-1236 formula-injection neutralization. |

---

## 3. Database Schema & Entity Relationships

All tables use UUID primary keys and `TIMESTAMPTZ` (`created_at`, `updated_at`) columns managed via Alembic migrations (`0001` through `0004`):

- **`users`**: `id`, `email` (unique indexed), `hashed_password`, `full_name`, `is_active`, `is_superuser`.
- **`expense_categories`**: `id`, `name`, `slug` (unique indexed), `description`, `color`, `icon`, `is_system`.
- **`receipts`**: `id`, `user_id` (FK `users.id`, indexed), `merchant_name`, `merchant_address`, `transaction_date` (indexed), `currency`, `subtotal`, `tax`, `discount`, `tip`, `total_amount` (`NUMERIC(12,2)`), `status` (`processing_status_enum`, indexed), `confidence_score`, `category`, `category_id` (FK `expense_categories.id`).
- **`receipt_files`**: `id`, `receipt_id` (FK `receipts.id`), `storage_path`, `original_filename`, `mime_type`, `file_size_bytes`, `file_hash_sha256` (indexed), `perceptual_hash`.
- **`ocr_results`**: `id`, `receipt_id` (unique FK `receipts.id`), `engine_name`, `language`, `word_count`, `average_confidence`, `duration_ms`, `full_text`, `words_json` (JSONB), `metadata_json` (JSONB).
- **`receipt_extractions`**: `id`, `receipt_id` (unique FK `receipts.id`), `extractor_name`, `is_fallback`, `merchant_data`, `transaction_data`, `financial_data`, `line_items_data`, `validation_results` (all JSONB), `overall_confidence`.
- **`receipt_corrections`**: `id`, `receipt_id` (FK `receipts.id`, indexed), `user_id` (FK `users.id`), `version`, `merchant_name`, `merchant_address`, `transaction_date`, `currency`, `receipt_number`, `payment_method`, `subtotal`, `tax`, `discount`, `tip`, `total`, `line_items_data`, `changed_fields`, `validation_results`, `notes`.
- **`receipt_audit_logs`**: `id`, `receipt_id` (FK `receipts.id`, indexed), `user_id` (FK `users.id`), `action`, `field_name`, `old_value`, `new_value`, `notes`, `created_at`.

---

## 4. End-to-End Data Flow

1. **Authentication**: User registers (`POST /api/v1/auth/register`) or logs in (`POST /api/v1/auth/login`), receiving an HS256 JWT in both the JSON response body and an `HttpOnly` cookie.
2. **Ingestion**: `POST /api/v1/receipts/upload` reads raw bytes, verifies magic-byte headers (`\xFF\xD8\xFF`, `\x89PNG\r\n\x1a\n`, `%PDF-`), checks image dimensions / PDF page count, computes SHA-256 and 64-bit dHash, writes the file to `<STORAGE_DIR>/<receipt_id>/<uuid>.<ext>`, and inserts `Receipt` (`status=uploaded`) + `ReceiptFile` scoped to `current_user.id`.
3. **OCR Processing**: `POST /api/v1/receipts/{id}/process` runs the OpenCV preprocessor and Tesseract OCR engine, persisting word bounding boxes and confidence metrics into `ocr_results`.
4. **Structured Extraction**: `POST /api/v1/receipts/{id}/extract` invokes the configured extractor (`OpenAIExtractor` or `RuleBasedExtractor` fallback), runs `FinancialValidator` and `ConfidenceEvaluator`, and upserts `receipt_extractions`.
5. **Human Review & Approval**: `GET /api/v1/receipts/{id}/review` returns the physical file URL, latest corrected or extracted fields, arithmetic validation issues, tenant-scoped duplicate candidates, and audit history. `PUT /api/v1/receipts/{id}/correct` appends a versioned `ReceiptCorrection` and field-level `ReceiptAuditLog` entries. `POST /api/v1/receipts/{id}/approve` transitions the receipt to `approved` only if `validation.is_valid` is true and `total > 0`.
6. **Analytics & Exports**: `/api/v1/analytics/*` and `/api/v1/exports/*` query approved receipts joined with a `DISTINCT ON (receipt_id)` latest-correction CTE, grouping strictly by currency and neutralizing CSV formula-injection prefixes.
