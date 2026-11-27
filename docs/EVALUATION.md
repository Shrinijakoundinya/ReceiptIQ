# ReceiptIQ — Reproducible OCR & Extraction Evaluation Report

## 1. Evaluation Overview & Exact Reproduction Commands

ReceiptIQ includes an automated, self-contained evaluation script ([`apps/backend/scripts/evaluate_pipeline.py`](../apps/backend/scripts/evaluate_pipeline.py)) and a performance benchmark script ([`apps/backend/scripts/benchmark_performance.py`](../apps/backend/scripts/benchmark_performance.py)).

To reproduce the OCR and extraction evaluation inside the `receiptiq-backend` Docker container (where Tesseract 5 and OpenCV are installed):

```bash
docker exec -e PYTHONPATH=/app receiptiq-backend python scripts/evaluate_pipeline.py
```

To reproduce the database, API latency, and memory performance benchmark (50 seeded receipts across 6 categories and 2 currencies):

```bash
docker exec -e PYTHONPATH=/app receiptiq-backend python scripts/benchmark_performance.py
```

### Runtime Environment
- **Container OS & Runtime:** Debian Linux (`python:3.11-slim`, Python `3.11.18`)
- **OCR Binary:** `tesseract-ocr` 5.x (`eng` traineddata, `--psm 6`)
- **Computer Vision Stack:** `opencv-python-headless==4.10.0.84`, `pillow==11.0.0`, `pypdfium2==4.30.0`
- **Database:** PostgreSQL 16 (`postgres:16-alpine`)

---

## 2. Dataset Provenance, Cohorts & Limitations

The evaluation protocol separates three distinct cohorts and refuses to fabricate ground-truth annotations where none exist:

| Cohort | Sample Count | Provenance & Description | License | Ground Truth Status |
| :--- | :--- | :--- | :--- | :--- |
| **Cohort A: Synthetic Ground-Truth Benchmark** | `10` receipts (`EVAL-001` through `EVAL-010`) | Programmatically generated inside `apps/backend/scripts/evaluate_pipeline.py` (`800x1000` PNGs, 24px typography, 20 total line items, varied merchants, dates, taxes, and discounts). Kept strictly separate from `apps/backend/tests/fixtures.py`. | Repository Source | **Verified Ground Truth** (Known by construction). |
| **Cohort B: Upstream Real-World Demo Samples** | `3` images (`main-street-restaurant-receipt.jpeg`, `paper-cash-sell-receipt-vector-23876532.jpg`, `receipt.jpg`) | Reference repository [`bhimrazy/receipt-ocr`](https://github.com/bhimrazy/receipt-ocr) (`images/` directory). | MIT License — Copyright (c) 2025 Bhimraj Yadav | **Unlabelled** (No verified human annotations exist; CER, WER, and field accuracy are **NOT EVALUATED**). |
| **Cohort C: Commercial Multimodal LLM** | `0` live API calls | `OpenAIExtractor` (`gpt-4o-mini` compatible client in `app/extractors/openai.py`). | N/A | **NOT EVALUATED** (Offline reproducibility mode; no paid external API calls executed). |

---

## 3. Metric Definitions & Methodology

### A. OCR Accuracy Metrics (Cohort A Only)
- **Character Error Rate (CER):**
  $$\text{CER} = \frac{\text{LevenshteinDistance}(\text{norm}(T_{\text{ref}}), \text{norm}(T_{\text{ocr}}))}{|\text{norm}(T_{\text{ref}})|}$$
  where $\text{norm}(\cdot)$ lowercases and collapses consecutive whitespace into a single space.
- **Word Error Rate (WER):**
  $$\text{WER} = \frac{\text{LevenshteinDistance}(\text{words}(T_{\text{ref}}), \text{words}(T_{\text{ocr}}))}{|\text{words}(T_{\text{ref}})|}$$
  where $\text{words}(\cdot)$ tokenizes lowercase text on whitespace.
- **Processing Latency (ms):** Wall-clock elapsed time (`time.perf_counter()`) covering `ImagePreprocessor.process()` plus `TesseractOCREngine.extract()`.
- **OCR Failure Rate:** Fraction of evaluated documents that raise an unhandled exception or return zero word tokens.

### B. Structured Extraction Metrics (Cohort A Only)
Evaluated per field across 8 fields: `merchant_name`, `transaction_date`, `currency`, `subtotal`, `tax`, `discount`, `total`, and `line_items`:
- **Exact-Match / Numeric Accuracy:** Case-insensitive trimmed string match for text/date/currency fields; exact `Decimal` equality (`==`) for monetary fields (`subtotal`, `tax`, `discount`, `total`); exact item count and sum of `line_total` equality for `line_items`.
- **Precision, Recall & F1:**
  $$\text{Precision} = \frac{\text{TP}}{\text{TP} + \text{FP}}, \quad \text{Recall} = \frac{\text{TP}}{\text{TP} + \text{FN}}, \quad \text{F1} = \frac{2 \cdot \text{Precision} \cdot \text{Recall}}{\text{Precision} + \text{Recall}}$$

### C. Separation of Heuristic Confidence vs. Actual Accuracy
- **Heuristic OCR Confidence (`0–100`)** is the arithmetic mean of Tesseract token confidence values.
- **Heuristic Extraction Confidence (`0.0000–1.0000`)** is a multi-signal routing score (`35%` OCR confidence + `35%` field completeness/grounding + `30%` arithmetic consistency, multiplied by `0.85` when fallback extraction is used).
- **Important:** Neither score is a calibrated statistical probability. High heuristic confidence does not guarantee zero extraction error, and low confidence (`< 0.70`) is used strictly to route records to `needs_review`.

---

## 4. Verified Evaluation Results — Cohort A (Synthetic Ground Truth, `N = 10`)

### A. OCR Metrics (`ImagePreprocessor -> Tesseract 5`)
| Metric | Verified Value (`N = 10`) |
| :--- | :---: |
| **Mean Character Error Rate (CER)** | `0.0030` (`0.30%`) |
| **Mean Word Error Rate (WER)** | `0.0313` (`3.13%`) |
| **Mean Preprocessing + OCR Latency** | `148.16 ms` |
| **OCR Failure Rate** | `0.0000` (`0.0%`) |
| **Mean Uncalibrated OCR Confidence** | `94.65 / 100.0` |

### B. End-to-End Field Extraction Metrics (`Tesseract 5 OCR -> RuleBasedExtractor`)
| Field | Exact-Match / Numeric Accuracy | Precision | Recall | F1 Score | Failure Count (`N = 10`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `merchant_name` | `1.0000` | `1.0000` | `1.0000` | `1.0000` | `0` |
| `transaction_date` | `1.0000` | `1.0000` | `1.0000` | `1.0000` | `0` |
| `currency` | `1.0000` | `1.0000` | `1.0000` | `1.0000` | `0` |
| `subtotal` | `1.0000` | `1.0000` | `1.0000` | `1.0000` | `0` |
| `tax` | `1.0000` | `1.0000` | `1.0000` | `1.0000` | `0` |
| `discount` | `1.0000` | `1.0000` | `1.0000` | `1.0000` | `0` |
| `total` | `1.0000` | `1.0000` | `1.0000` | `1.0000` | `0` |
| `line_items` | `1.0000` | `1.0000` | `1.0000` | `1.0000` | `0` |

- **Mean Uncalibrated Extraction Confidence:** `0.8380` (reflecting the `0.85x` fallback penalty).

---

## 5. Operational Evaluation — Cohort B (Unlabelled Real-World Demo Images, `N = 3`)

Executed with real OpenCV preprocessing + Tesseract 5 OCR + `RuleBasedExtractor` inside `receiptiq-backend`:

| Sample Filename | File Size | Total Latency | OCR Words | Uncalibrated OCR Conf | Uncalibrated Extraction Conf | Arithmetic Consistent? | Extracted Total | Ground-Truth CER / WER / Field Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `main-street-restaurant-receipt.jpeg` | `185,889 B` | `644.74 ms` | `94` | `67.10` | `0.7300` | `True` | `29.01` | **NOT EVALUATED** (No ground-truth labels) |
| `paper-cash-sell-receipt-vector-23876532.jpg` | `110,678 B` | `217.69 ms` | `42` | `87.98` | `0.6200` | `False` (Routed to `needs_review`) | `76.80` | **NOT EVALUATED** (No ground-truth labels) |
| `receipt.jpg` | `167,709 B` | `705.60 ms` | `281` | `46.35` | `0.6800` | `True` (Routed to `needs_review` `<0.70` conf) | `185.00` | **NOT EVALUATED** (No ground-truth labels) |

---

## 6. Critical Limitations of the Benchmark

1. **Synthetic Results Do Not Generalize to Real-World Physical Receipts:** The `1.0000` (`100%`) extraction accuracy and `0.30%` CER on Cohort A are achieved on clean, digitally rendered 10-receipt synthetic images whose layout matches `RuleBasedExtractor`'s regular grammar. Real-world thermal paper receipts suffer from creases, faded ink, skewed camera angles, and non-standard multi-column layouts.
2. **Role of Human-in-the-Loop Review:** As demonstrated by Cohort B (where two of the three real-world images automatically route to `needs_review` due to arithmetic inconsistency or `< 0.70` confidence), the deterministic validator and human review workflow are essential safety nets when OCR or regex parsing encounters complex real-world layouts.
3. **Commercial LLM Provider Not Benchmarked:** `OpenAIExtractor` (`gpt-4o-mini`) is tested via deterministic unit mocks (`tests/test_extractors.py`) rather than live paid API calls.
