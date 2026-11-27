# Upstream Attribution & Intellectual Property Notice

## Upstream Project Reference
- **Repository:** `receipt-ocr`
- **Original Author:** Bhimraj Yadav
- **Upstream URL:** https://github.com/bhimrazy/receipt-ocr
- **License:** MIT License (Copyright (c) 2025 Bhimraj Yadav)

## Nature of Derived and Adapted Components
ReceiptIQ is an independent, production-grade AI receipt intelligence platform developed independently from first principles. During Phase 0, the upstream repository was audited at `C:\dev\receipt-ocr` to evaluate design patterns and computer vision OCR techniques.

### Specific Reused and Adapted Concepts:
1. **Aspect-Ratio Preserving Base64 Image Resizing:**
   - Conceptual approach from `src/receipt_ocr/utils.py:encode_image_to_base64` using PIL Lanczos downsampling.
2. **Four-Point Perspective Transform Principles:**
   - Mathematical concepts for transforming bounding contours into bird's-eye receipt perspective based on `imutils.perspective.four_point_transform`.

### Independent Architecture & Clean-Room Components:
1. **Unified Pipeline Architecture:**
   - Unlike the upstream project where Tesseract OCR and LLM vision extraction are completely separated and unlinked, ReceiptIQ synthesizes computer vision bounding boxes and token coordinates with structured LLM extractions.
2. **Deterministic Financial Validation:**
   - Entirely original decimal-safe arithmetic validation engine ($Subtotal + Tax - Discount = Total$, line item sums, rounding tolerance reconciliation).
3. **Evidence-Based Confidence Scoring:**
   - Multi-signal Bayesian evidence scorer combining OCR word-level confidence, token bounding box grounding, and financial consistency.
4. **Relational Database & Multi-Tenancy:**
   - Complete PostgreSQL relational data model with Alembic migrations, SQLAlchemy 2.0 async sessions, and tenant isolation.
5. **Modern Frontend Experience:**
   - React 18 + Vite + TypeScript + Tailwind CSS application providing human-in-the-loop review interfaces.

## License Compliance
ReceiptIQ preserves all applicable copyright and MIT license obligations. The upstream repository remains unmodified at its original location.
