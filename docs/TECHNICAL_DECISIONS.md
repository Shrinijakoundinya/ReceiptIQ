# Architecture Decision Records (ADR) — ReceiptIQ

## ADR 001: Monorepo Structure for Full-Stack Synchronization
- **Status:** Accepted (Phase 1)
- **Context:** The platform requires tight schema consistency between the backend data contracts (Pydantic v2 / OpenAPI) and frontend data consumption (TypeScript).
- **Decision:** Adopt a modular monorepo structure with `apps/backend/` (FastAPI) and `apps/frontend/` (React + Vite + TypeScript), supported by shared configuration and container definitions in the root.
- **Consequences:** Simplified cross-stack local development and unified CI/CD while maintaining clean service boundaries for future service decoupling.

## ADR 002: Decimal-Safe Financial Representation
- **Status:** Accepted (Phase 1)
- **Context:** Financial applications must never use floating-point types due to IEEE 754 precision errors (e.g. `0.1 + 0.2 != 0.3`).
- **Decision:** All monetary amounts are modeled using Python `decimal.Decimal` in application logic and PostgreSQL `NUMERIC(12, 2)` in the persistence layer.
- **Consequences:** Guarantees zero arithmetic drift across line item summation, tax computation, and currency conversions.

## ADR 003: FastAPI & SQLAlchemy 2.0 with Asyncpg
- **Status:** Accepted (Phase 1)
- **Context:** High throughput receipt ingestion benefits from asynchronous non-blocking I/O during network calls and database queries.
- **Decision:** Use FastAPI with SQLAlchemy 2.0 declarative models and asyncpg for async database access, while retaining psycopg2 for synchronous migrations via Alembic.
- **Consequences:** High-performance async database pool with standard Alembic schema evolution tooling.

## ADR 004: Evidence-Based Multi-Signal Confidence Calibration
- **Status:** Accepted (Phase 1, Implemented in Phase 3)
- **Context:** LLM self-reported confidence is uncalibrated and prone to hallucinations.
- **Decision:** Compute field-level confidence strictly from observable evidence: OCR character/word confidence, bounding box grounding, and financial arithmetic consistency.
- **Consequences:** Robust, auditable confidence metrics that accurately route uncertain receipts to human review.

## ADR 005: Provider-Agnostic LLM Extraction with Deterministic Rule-Based Fallback
- **Status:** Accepted (Phase 3)
- **Context:** Commercial LLM APIs may experience latency spikes, rate limits (HTTP 429), timeouts, or service outages. Furthermore, development and testing environments must function seamlessly without requiring active commercial API keys or incurring token costs.
- **Decision:** Implement a `BaseReceiptExtractor` abstraction supporting an OpenAI-compatible HTTP client and a resilient deterministic `RuleBasedExtractor` fallback. If an LLM call fails, times out, or lacks credentials, the system automatically falls back to regex-based layout parsing, clearly flagging `is_fallback: True` and adjusting confidence scores.
- **Consequences:** 100% offline availability for essential fields (merchant, date, total, tax, line items), zero reliance on paid APIs during automated CI runs, and guaranteed uptime.

## ADR 006: Decoupled Extraction Persistence and Idempotent Upsert Strategy
- **Status:** Accepted (Phase 3)
- **Context:** Receipts undergo multi-stage transformations (Upload -> Ingestion -> OCR -> AI Extraction -> Human Review). Storing extraction output directly inside raw OCR or receipt tables risks inconsistent states and schema bloat.
- **Decision:** Separate raw OCR output (`ocr_results`) from structured extraction models (`receipt_extractions`). Enforce a unique 1-to-1 relationship on `receipt_id` with idempotent upsert semantics so that re-processing updates the single authoritative record rather than corrupting state.
- **Consequences:** Clean relational boundary, immutable historical OCR evidence, and auditability.

