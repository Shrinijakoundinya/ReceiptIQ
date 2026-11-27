# ReceiptIQ — Reproducible OCR & Extraction Evaluation Report

## 1. Evaluation Protocol & Reproducibility

To run the reproducible OCR and structured extraction evaluation suite inside the container environment (where Tesseract 5 is installed):

```bash
docker exec -e PYTHONPATH=/app receiptiq-backend python scripts/evaluate_pipeline.py
```

The evaluation script (`apps/backend/scripts/evaluate_pipeline.py`) strictly separates:
1. **Uncalibrated Heuristic Confidence Scores** (`ocr_result.average_confidence` and `ConfidenceEvaluator.evaluate()`) from **Actual Ground-Truth Accuracy**. Heuristic confidence scores are composite evidence indicators used for human-review routing (`< 0.70` routes to `needs_review`) and must **never** be interpreted as calibrated statistical probabilities.
2. **Synthetic Ground-Truth Evaluation Samples** (where exact character, word, and field ground truth exists by construction) from **Unlabelled Real-World Demo Images** (where ground-truth accuracy metrics are explicitly marked `NOT EVALUATED`).

---

## 2. Dataset Provenance, Licensing & Limitations

| Cohort | Sample Count | Source & Provenance | License | Ground-Truth Labels Available? |
| :--- | :--- | :--- | :--- | :--- |
| **Cohort A: Synthetic Ground-Truth Suite** | `10` receipts (`EVAL-001` to `EVAL-010`) | Programmatically generated in `apps/backend/scripts/evaluate_pipeline.py` (`800x1000` PNGs, 24px typography, completely separate from `tests/fixtures.py`). | Proprietary / Internal Repository Code | **Yes** (Exact raw text, merchant, date, currency, subtotal, tax, discount, total, and 20 line items known by construction). |
| **Cohort B: Upstream Real-World Demo Images** | `3` images (`main-street-restaurant-receipt.jpeg`, `paper-cash-sell-receipt-vector-23876532.jpg`, `receipt.jpg`) | Reference repository `bhimrazy/receipt-ocr` (`C:\dev\receipt-ocr\images\`). | MIT License — Copyright (c) 2025 Bhimraj Yadav | **No** (Unlabelled demo images; no verified human annotations exist. Ground-truth accuracy is **NOT EVALUATED**). |
| **Cohort C: Commercial LLM Provider** | `0` live API calls | `OpenAIExtractor` (`gpt-4o-mini`) | N/A | **NOT EVALUATED** (Offline reproducible evaluation mode without paid external API calls). |

---

## 3. Verified OCR Metrics (Cohort A — `N = 10`, Tesseract 5)

| Metric | Measured Result | Methodology |
| :--- | :--- | :--- |
| **Character Error Rate (CER)** | **`0.0030` (`0.30%`)** | Normalized character-level Levenshtein edit distance divided by ground-truth character count. |
| **Word Error Rate (WER)** | **`0.0313` (`3.13%`)** | Whitespace-tokenized word-level Levenshtein edit distance divided by ground-truth word count. |
| **Mean Preprocessing + OCR Latency** | **`148.16 ms`** | End-to-end wall-clock duration for OpenCV `ImagePreprocessor.process()` + `TesseractOCREngine.extract()`. |
| **OCR Failure Rate** | **`0.0000` (`0.0%`)** | Fraction of samples throwing an exception or returning 0 tokens. |
| **Mean Heuristic OCR Confidence (Uncalibrated)** | **`94.65 / 100.0`** | Mean of Tesseract token-level confidence scores (`data["conf"] >= 0`). |

> **Engineering Defect Found & Fixed via Evaluation Pipeline:**  
> During initial Phase 7 benchmarking of `TesseractOCREngine.extract()` (`app/ocr/tesseract.py`), line breaks were tracked using only Tesseract's `line_num`. Because Tesseract resets `line_num = 1` at the start of every new paragraph (`par_num`) or block (`block_num`), adjacent single-line paragraphs (`Subtotal:` and `Tax:`) were collapsed onto one line, causing end-to-end `tax` extraction accuracy to drop to `0.0000`. Updating `TesseractOCREngine.extract()` to group lines by the composite tuple `(page_num, block_num, par_num, line_num)` restored proper newline boundaries across blocks and paragraphs.

---

## 4. Verified Structured Extraction Metrics (Cohort A — `N = 10`, `RuleBasedExtractor`)

Evaluated end-to-end (`Image -> OpenCV Preprocessor -> Tesseract 5 OCR -> RuleBasedExtractor`) across all 10 synthetic ground-truth receipts:

| Field | Exact-Match / Numeric Accuracy | Precision | Recall | F1 Score | Failure Count (`N=10`) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Merchant Name** | `1.0000` | `1.0000` | `1.0000` | `1.0000` | `0` |
| **Transaction Date** | `1.0000` | `1.0000` | `1.0000` | `1.0000` | `0` |
| **Currency** | `1.0000` | `1.0000` | `1.0000` | `1.0000` | `0` |
| **Subtotal** | `1.0000` | `1.0000` | `1.0000` | `1.0000` | `0` |
| **Tax** | `1.0000` | `1.0000` | `1.0000` | `1.0000` | `0` |
| **Discount** | `1.0000` | `1.0000` | `1.0000` | `1.0000` | `0` |
| **Total** | `1.0000` | `1.0000` | `1.0000` | `1.0000` | `0` |
| **Line Items** | `1.0000` | `1.0000` | `1.0000` | `1.0000` | `0` |

- **Mean Heuristic Extraction Confidence (Uncalibrated):** `0.8380` (includes the intentional `0.85x` fallback penalty applied by `ConfidenceEvaluator` whenever `is_fallback=True`).

---

## 5. Operational Evaluation on Upstream Real-World Demo Images (Cohort B — `N = 3`)

Because no verified human ground-truth annotations exist for the 3 upstream images in `C:\dev\receipt-ocr\images`, CER, WER, and field accuracy are explicitly reported as **`NOT EVALUATED`**:

| Filename | Size (Bytes) | Total Latency (ms) | OCR Word Count | Uncalibrated OCR Confidence | Uncalibrated Extraction Confidence | Arithmetic Consistent? | Extracted Total | CER / WER / Field Accuracy |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `main-street-restaurant-receipt.jpeg` | `185,889` | `644.74 ms` | `94` | `67.10` | `0.7300` | `True` | `29.01` | **NOT EVALUATED** |
| `paper-cash-sell-receipt-vector-23876532.jpg` | `110,678` | `217.69 ms` | `42` | `87.98` | `0.6200` | `False` (routed to `needs_review`) | `76.80` | **NOT EVALUATED** |
| `receipt.jpg` | `167,709` | `705.60 ms` | `281` | `46.35` | `0.6800` | `True` (routed to `needs_review` due to `<0.70` conf) | `185.00` | **NOT EVALUATED** |

---

## 6. Evaluation Limitations

1. **Synthetic Typography vs. Physical Thermal Paper**: Cohort A uses clean digital rendering (`800x1000` PNGs) where Tesseract 5 achieves `0.30%` CER and `RuleBasedExtractor` matches the regular layout patterns (`100%`). Real-world crumpled, faded, or handwritten thermal receipts exhibit much higher OCR noise and layout variability (as seen in Cohort B's `46.35–87.98` OCR confidence range), frequently requiring either the multimodal LLM extractor (`OpenAIExtractor`) or human correction via the Phase 4 review interface.
2. **Lack of Large Public Annotated Corpus in Repo**: No large public dataset (such as SROIE or CORD) is bundled in the repository to avoid redistributing third-party datasets with restrictive or unclear licenses.
