# Architecture Decision Records (ADR) — ReceiptIQ

## ADR 001: Monorepo Structure for Full-Stack Synchronization
- **Status:** Accepted (Phase 1)
- **Context:** The platform requires tight schema consistency between the backend data contracts (Pydantic v2 / OpenAPI) and frontend data consumption (TypeScript).
- **Decision:** Adopt a modular monorepo structure with `apps/backend/` (FastAPI) and `apps/frontend/` (React + Vite + TypeScript), supported by shared configuration and container definitions in the root.
- **Consequences:** Simplified cross-stack local development and unified CI/CD while maintaining clean service boundaries.

## ADR 002: Decimal-Safe Financial Representation
- **Status:** Accepted (Phase 1)
- **Context:** Financial applications must never use floating-point types due to IEEE 754 precision errors (`0.1 + 0.2 != 0.3`).
- **Decision:** All monetary amounts are modeled using Python `decimal.Decimal` in application logic and PostgreSQL `NUMERIC(12, 2)` in the persistence layer.
- **Consequences:** Guarantees zero arithmetic drift across line item summation, tax computation, analytics aggregations, and CSV/JSON exports.

## ADR 003: FastAPI & SQLAlchemy 2.0 with Asyncpg (`NullPool`)
- **Status:** Accepted (Phase 1, Refined in Phase 5)
- **Context:** High-throughput receipt ingestion benefits from asynchronous I/O, while Starlette's `TestClient` creates per-request portal event loops during testing.
- **Decision:** Use FastAPI with SQLAlchemy 2.0 declarative models and `asyncpg` configured with `NullPool` and bounded connection/command timeouts (`timeout=5s, command_timeout=15s`), while retaining `psycopg2` for synchronous Alembic migrations.
- **Consequences:** Eliminates cross-event-loop connection reuse errors and prevents indefinite socket hangs when the database is unreachable.

## ADR 004: Evidence-Based Multi-Signal Confidence Scoring (Uncalibrated Heuristic)
- **Status:** Accepted (Phase 3)
- **Context:** LLM self-reported confidence is uncalibrated and prone to hallucination.
- **Decision:** Compute field-level and overall receipt confidence from observable evidence: OCR character/word confidence (`35%`), field completeness & OCR text grounding (`35%`), and deterministic arithmetic reconciliation (`30%`), applying a `0.85x` multiplier when fallback parsing is used.
- **Consequences:** Auditable routing metric (`< 0.70` routes to `needs_review`). Documented explicitly as a heuristic routing score rather than a calibrated statistical probability.

## ADR 005: Provider-Agnostic LLM Extraction with Deterministic Rule-Based Fallback
- **Status:** Accepted (Phase 3)
- **Context:** Commercial LLM APIs may experience latency spikes, rate limits, or outages, and CI/local testing must run offline without paid API keys.
- **Decision:** Implement `BaseReceiptExtractor` supporting `OpenAIExtractor` and an automatic `RuleBasedExtractor` fallback.
- **Consequences:** 100% offline availability for essential fields and zero paid API calls during automated test and CI runs.

## ADR 006: Decoupled Extraction Persistence and Idempotent Upsert Strategy
- **Status:** Accepted (Phase 3)
- **Context:** Receipts undergo multi-stage transformations (Upload -> OCR -> Extraction -> Review).
- **Decision:** Separate raw OCR output (`ocr_results`) from structured extraction models (`receipt_extractions`) with a 1-to-1 unique constraint on `receipt_id` and idempotent upsert semantics.
- **Consequences:** Clean relational boundary, preserved raw OCR evidence, and safe re-extraction.

## ADR 007: Versioned Human Corrections and Immutable Audit Trail
- **Status:** Accepted (Phase 4)
- **Context:** Financial compliance requires full transparency into human overrides of automated extractions.
- **Decision:** Persist human edits as versioned `ReceiptCorrection` records (`version = 1, 2, ...`) and write immutable `ReceiptAuditLog` entries for every changed field and state transition (`FIELD_CORRECTION`, `CATEGORY_CHANGED`, `APPROVE`, `REJECT`). Block approval if critical arithmetic discrepancies remain.
- **Consequences:** Full auditability and non-destructive preservation of original AI extraction outputs.

## ADR 008: Multi-Vector Non-Destructive Duplicate Detection with Tenant Privacy
- **Status:** Accepted (Phase 4, Hardened in Phase 5)
- **Context:** Duplicate receipts may be identical files, re-compressed images, or separate photos of the same transaction, but cross-tenant duplicate checks would leak confidential data across users.
- **Decision:** Combine exact SHA-256 matching, 64-bit perceptual difference hashing (`dHash`, Hamming distance $\le 10$), and metadata matching, strictly scoped to `Receipt.user_id == current_user.id`.
- **Consequences:** Detects duplicate expense submissions while guaranteeing zero cross-tenant information disclosure.

## ADR 009: Single-Pass PostgreSQL `DISTINCT ON` CTE Analytics & Strict Currency Isolation
- **Status:** Accepted (Phase 6)
- **Context:** Analytics must reflect the latest human correction version without double-counting receipts that have multiple correction versions, and must never add different currencies together.
- **Decision:** Use a PostgreSQL `SELECT DISTINCT ON (receipt_id) ... ORDER BY receipt_id, version DESC` CTE left-joined to `receipts`, aggregating `COALESCE(latest_corrections.total, receipts.total_amount, 0.00)` exclusively over `status = 'approved'` and grouping all monetary totals by ISO currency code.
- **Consequences:** Single-pass SQL aggregation (~40–47 ms for 50 receipts), zero N+1 queries, zero double-counting, and multi-currency financial integrity.
