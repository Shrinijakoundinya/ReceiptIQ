# ReceiptIQ — Resume & Portfolio Descriptions

## A. Resume Project Entry

**ReceiptIQ — Multi-Tenant AI Receipt Intelligence & Financial Analytics Platform**  
*Full-Stack Software & AI/ML Engineering Project* | **Stack:** Python 3.11, FastAPI, PostgreSQL 16, SQLAlchemy 2.0 (`asyncpg`), OpenCV, Tesseract 5, Pydantic v2, React 18, TypeScript, Tailwind CSS, Docker, GitHub Actions

- **Architected an end-to-end financial document pipeline** combining magic-byte file verification, a 10-stage OpenCV image/PDF preprocessor, and Tesseract 5 word-level bounding-box OCR (`image_to_data`) with a provider-independent LLM extraction engine and deterministic regex fallback.
- **Enforced strict financial correctness and human-in-the-loop compliance** using Python `Decimal` and PostgreSQL `NUMERIC(12, 2)` arithmetic reconciliation ($\text{Subtotal} + \text{Tax} - \text{Discount} + \text{Tip} = \text{Total}$), versioned field corrections, immutable audit logs, and an approval gate that blocks unresolved discrepancies.
- **Engineered multi-tenant security and data isolation** with `bcrypt` password hashing, HS256 JWT authentication, sliding-window auth rate limiting, directory-traversal containment, and tenant-scoped duplicate detection (SHA-256, 64-bit perceptual dHash, and metadata matching) that prevents cross-tenant data leakage.
- **Built a real-time multi-currency analytics dashboard and export engine** utilizing single-pass PostgreSQL `DISTINCT ON` latest-correction CTEs (~40–47 ms mean API response latency across 50 seeded receipts) and CWE-1236 formula-sanitized CSV/JSON exports without mixing distinct currencies.
- **Established a 73-test automated regression suite and reproducible OCR/extraction benchmark**, diagnosing and fixing a Tesseract paragraph line-numbering reset bug to achieve `0.30%` Character Error Rate (`3.13%` WER) and `100%` field extraction accuracy across a 10-receipt synthetic ground-truth benchmark.

---

## B. Short Portfolio Website Description (68 Words)

**ReceiptIQ** is a full-stack, multi-tenant receipt intelligence and expense analytics platform built with FastAPI, PostgreSQL 16, OpenCV, Tesseract 5, and React 18 + TypeScript. It pairs computer-vision preprocessing and word-level OCR with LLM/deterministic fallback extraction, `Decimal`-safe arithmetic reconciliation, versioned human review with immutable audit logs, tenant-isolated perceptual duplicate detection, and multi-currency SQL analytics with CWE-1236 formula-safe CSV and JSON exports—verified by 73 automated tests.

---

## C. GitHub Repository Tagline

> Multi-tenant AI receipt intelligence and expense analytics platform: OpenCV preprocessing, Tesseract 5 word-box OCR, LLM + deterministic fallback extraction, Decimal financial validation, human-in-the-loop audit trails, and multi-currency PostgreSQL analytics (FastAPI, React 18, TypeScript, Docker).

---

## D. Engineering Skills Demonstrated

- **Backend Systems & API Engineering:** Python 3.11, FastAPI, asynchronous I/O (`asyncpg`), Pydantic v2 data contracts, dependency injection, custom HTTP security middleware, sliding-window rate limiting, liveness/readiness probes.
- **Database Engineering & Financial Modeling:** PostgreSQL 16, SQLAlchemy 2.0 ORM, Alembic schema migrations, `NUMERIC(12, 2)` / `Decimal` precision, `SELECT DISTINCT ON` Common Table Expressions (CTEs), multi-currency isolation, N+1 query elimination.
- **Computer Vision, OCR & AI Extraction:** OpenCV (`opencv-python-headless`) image restoration (CLAHE, bilateral denoising, adaptive thresholding, deskewing), `pypdfium2` PDF rasterization, Tesseract 5 `image_to_data` bounding-box extraction, provider-agnostic LLM extraction with offline deterministic fallback, Levenshtein CER/WER evaluation.
- **Application Security (AppSec):** `bcrypt` password hashing, HS256 JWT authentication, strict multi-tenant IDOR & duplicate-oracle prevention, magic-byte upload inspection, 50 MP decompression-bomb mitigation, path-traversal containment, CWE-1236 CSV formula-injection neutralization.
- **Frontend Engineering:** React 18, TypeScript 5, Vite 5, Tailwind CSS 3, context-based auth state management, split-screen document review UX, interactive multi-currency analytics charts.
- **DevOps, Testing & Reproducibility:** Docker & Docker Compose (non-root container hardening, production override), GitHub Actions CI (PostgreSQL service container, migration validation, secret scanning), `pytest` (73 tests) with `faulthandler` deadlock diagnostics.
