"""Reproducible OCR and Structured Extraction Evaluation Pipeline for ReceiptIQ.

Evaluates:
1. Cohort A — Synthetic Ground-Truth Dataset (10 programmatic receipts with known ground truth,
   strictly separate from application unit-test fixtures):
   - OCR Character Error Rate (CER), Word Error Rate (WER), latency (ms), and failure rate.
   - Field-level extraction exact-match / numeric accuracy, Precision, Recall, F1, and failure counts
     across: merchant_name, transaction_date, currency, subtotal, tax, discount, total, line_items.
   - Comparison between actual accuracy and heuristic confidence scores.
2. Cohort B — Real-World Unlabelled Upstream Demo Samples (C:\\dev\\receipt-ocr\\images, MIT License):
   - Measured preprocessing & OCR latency, word count, heuristic confidence, and arithmetic consistency.
   - Ground-truth accuracy metrics explicitly marked NOT EVALUATED (no ground-truth labels exist).
"""

import asyncio
from dataclasses import asdict, dataclass
from decimal import Decimal
import io
import json
from pathlib import Path
import time
from typing import Any, Dict, List, Optional
from PIL import Image, ImageDraw, ImageFont

from app.extractors.rule_based import RuleBasedExtractor
from app.ocr.base import OCRResult
from app.ocr.factory import get_ocr_engine
from app.processors.image import ImagePreprocessor
from app.validators.confidence import ConfidenceEvaluator
from app.validators.financial import FinancialValidator


@dataclass
class GroundTruthSample:
    sample_id: str
    raw_text: str
    merchant_name: str
    transaction_date: str
    currency: str
    subtotal: Decimal
    tax: Decimal
    discount: Decimal
    total: Decimal
    line_items: List[Dict[str, Any]]


SYNTHETIC_EVAL_DATASET: List[GroundTruthSample] = [
    GroundTruthSample(
        sample_id="EVAL-001",
        raw_text="METRO FRESH MARKET\nDate: 2026-10-05\nApples 2 x 3.00 6.00\nBread 1 x 4.00 4.00\nSubtotal: 10.00\nTax: 0.80\nTotal: $10.80",
        merchant_name="METRO FRESH MARKET",
        transaction_date="2026-10-05",
        currency="USD",
        subtotal=Decimal("10.00"),
        tax=Decimal("0.80"),
        discount=Decimal("0.00"),
        total=Decimal("10.80"),
        line_items=[
            {"description": "Apples", "quantity": Decimal("2"), "unit_price": Decimal("3.00"), "line_total": Decimal("6.00")},
            {"description": "Bread", "quantity": Decimal("1"), "unit_price": Decimal("4.00"), "line_total": Decimal("4.00")},
        ],
    ),
    GroundTruthSample(
        sample_id="EVAL-002",
        raw_text="APEX OFFICE DEPOT\nDate: 2026-10-12\nPrinter Paper 3 x 12.00 36.00\nInk Cartridge 1 x 24.00 24.00\nSubtotal: 60.00\nTax: 4.80\nTotal: $64.80",
        merchant_name="APEX OFFICE DEPOT",
        transaction_date="2026-10-12",
        currency="USD",
        subtotal=Decimal("60.00"),
        tax=Decimal("4.80"),
        discount=Decimal("0.00"),
        total=Decimal("64.80"),
        line_items=[
            {"description": "Printer Paper", "quantity": Decimal("3"), "unit_price": Decimal("12.00"), "line_total": Decimal("36.00")},
            {"description": "Ink Cartridge", "quantity": Decimal("1"), "unit_price": Decimal("24.00"), "line_total": Decimal("24.00")},
        ],
    ),
    GroundTruthSample(
        sample_id="EVAL-003",
        raw_text="HARBOR COFFEE ROASTERS\nDate: 2026-10-18\nEspresso 2 x 4.50 9.00\nCroissant 2 x 3.50 7.00\nSubtotal: 16.00\nTax: 1.28\nTotal: $17.28",
        merchant_name="HARBOR COFFEE ROASTERS",
        transaction_date="2026-10-18",
        currency="USD",
        subtotal=Decimal("16.00"),
        tax=Decimal("1.28"),
        discount=Decimal("0.00"),
        total=Decimal("17.28"),
        line_items=[
            {"description": "Espresso", "quantity": Decimal("2"), "unit_price": Decimal("4.50"), "line_total": Decimal("9.00")},
            {"description": "Croissant", "quantity": Decimal("2"), "unit_price": Decimal("3.50"), "line_total": Decimal("7.00")},
        ],
    ),
    GroundTruthSample(
        sample_id="EVAL-004",
        raw_text="CITY PHARMACY CARE\nDate: 2026-10-22\nVitamins 1 x 15.00 15.00\nBandages 2 x 5.00 10.00\nSubtotal: 25.00\nTax: 2.00\nTotal: $27.00",
        merchant_name="CITY PHARMACY CARE",
        transaction_date="2026-10-22",
        currency="USD",
        subtotal=Decimal("25.00"),
        tax=Decimal("2.00"),
        discount=Decimal("0.00"),
        total=Decimal("27.00"),
        line_items=[
            {"description": "Vitamins", "quantity": Decimal("1"), "unit_price": Decimal("15.00"), "line_total": Decimal("15.00")},
            {"description": "Bandages", "quantity": Decimal("2"), "unit_price": Decimal("5.00"), "line_total": Decimal("10.00")},
        ],
    ),
    GroundTruthSample(
        sample_id="EVAL-005",
        raw_text="NORTHSTAR HARDWARE\nDate: 2026-11-01\nWrench Set 1 x 45.00 45.00\nWork Gloves 2 x 10.00 20.00\nSubtotal: 65.00\nDiscount: 5.00\nTax: 4.80\nTotal: $64.80",
        merchant_name="NORTHSTAR HARDWARE",
        transaction_date="2026-11-01",
        currency="USD",
        subtotal=Decimal("65.00"),
        tax=Decimal("4.80"),
        discount=Decimal("5.00"),
        total=Decimal("64.80"),
        line_items=[
            {"description": "Wrench Set", "quantity": Decimal("1"), "unit_price": Decimal("45.00"), "line_total": Decimal("45.00")},
            {"description": "Work Gloves", "quantity": Decimal("2"), "unit_price": Decimal("10.00"), "line_total": Decimal("20.00")},
        ],
    ),
    GroundTruthSample(
        sample_id="EVAL-006",
        raw_text="GREENVALLEY BOOKS\nDate: 2026-11-04\nPython Handbook 1 x 40.00 40.00\nNotebook 3 x 5.00 15.00\nSubtotal: 55.00\nTax: 4.40\nTotal: $59.40",
        merchant_name="GREENVALLEY BOOKS",
        transaction_date="2026-11-04",
        currency="USD",
        subtotal=Decimal("55.00"),
        tax=Decimal("4.40"),
        discount=Decimal("0.00"),
        total=Decimal("59.40"),
        line_items=[
            {"description": "Python Handbook", "quantity": Decimal("1"), "unit_price": Decimal("40.00"), "line_total": Decimal("40.00")},
            {"description": "Notebook", "quantity": Decimal("3"), "unit_price": Decimal("5.00"), "line_total": Decimal("15.00")},
        ],
    ),
    GroundTruthSample(
        sample_id="EVAL-007",
        raw_text="SUNRISE BAKERY\nDate: 2026-11-08\nSourdough Loaf 2 x 6.50 13.00\nMuffin 4 x 2.50 10.00\nSubtotal: 23.00\nTax: 1.84\nTotal: $24.84",
        merchant_name="SUNRISE BAKERY",
        transaction_date="2026-11-08",
        currency="USD",
        subtotal=Decimal("23.00"),
        tax=Decimal("1.84"),
        discount=Decimal("0.00"),
        total=Decimal("24.84"),
        line_items=[
            {"description": "Sourdough Loaf", "quantity": Decimal("2"), "unit_price": Decimal("6.50"), "line_total": Decimal("13.00")},
            {"description": "Muffin", "quantity": Decimal("4"), "unit_price": Decimal("2.50"), "line_total": Decimal("10.00")},
        ],
    ),
    GroundTruthSample(
        sample_id="EVAL-008",
        raw_text="PACIFIC TRANSIT FUEL\nDate: 2026-11-11\nUnleaded Fuel 10 x 3.80 38.00\nCar Wash 1 x 12.00 12.00\nSubtotal: 50.00\nTax: 4.00\nTotal: $54.00",
        merchant_name="PACIFIC TRANSIT FUEL",
        transaction_date="2026-11-11",
        currency="USD",
        subtotal=Decimal("50.00"),
        tax=Decimal("4.00"),
        discount=Decimal("0.00"),
        total=Decimal("54.00"),
        line_items=[
            {"description": "Unleaded Fuel", "quantity": Decimal("10"), "unit_price": Decimal("3.80"), "line_total": Decimal("38.00")},
            {"description": "Car Wash", "quantity": Decimal("1"), "unit_price": Decimal("12.00"), "line_total": Decimal("12.00")},
        ],
    ),
    GroundTruthSample(
        sample_id="EVAL-009",
        raw_text="ALPINE OUTDOOR GEAR\nDate: 2026-11-15\nThermal Bottle 1 x 28.00 28.00\nTrail Socks 2 x 11.00 22.00\nSubtotal: 50.00\nDiscount: 10.00\nTax: 3.20\nTotal: $43.20",
        merchant_name="ALPINE OUTDOOR GEAR",
        transaction_date="2026-11-15",
        currency="USD",
        subtotal=Decimal("50.00"),
        tax=Decimal("3.20"),
        discount=Decimal("10.00"),
        total=Decimal("43.20"),
        line_items=[
            {"description": "Thermal Bottle", "quantity": Decimal("1"), "unit_price": Decimal("28.00"), "line_total": Decimal("28.00")},
            {"description": "Trail Socks", "quantity": Decimal("2"), "unit_price": Decimal("11.00"), "line_total": Decimal("22.00")},
        ],
    ),
    GroundTruthSample(
        sample_id="EVAL-010",
        raw_text="URBAN BISTRO DINER\nDate: 2026-11-20\nGrilled Salmon 1 x 22.00 22.00\nIced Tea 2 x 3.00 6.00\nSubtotal: 28.00\nTax: 2.24\nTotal: $30.24",
        merchant_name="URBAN BISTRO DINER",
        transaction_date="2026-11-20",
        currency="USD",
        subtotal=Decimal("28.00"),
        tax=Decimal("2.24"),
        discount=Decimal("0.00"),
        total=Decimal("30.24"),
        line_items=[
            {"description": "Grilled Salmon", "quantity": Decimal("1"), "unit_price": Decimal("22.00"), "line_total": Decimal("22.00")},
            {"description": "Iced Tea", "quantity": Decimal("2"), "unit_price": Decimal("3.00"), "line_total": Decimal("6.00")},
        ],
    ),
]


def levenshtein_distance(seq1: Any, seq2: Any) -> int:
    """Computes exact Levenshtein edit distance between two sequences (characters or word tokens)."""
    m, n = len(seq1), len(seq2)
    dp = list(range(n + 1))
    for i in range(1, m + 1):
        prev = dp[0]
        dp[0] = i
        for j in range(1, n + 1):
            temp = dp[j]
            cost = 0 if seq1[i - 1] == seq2[j - 1] else 1
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev + cost)
            prev = temp
    return dp[n]


def compute_cer(reference: str, hypothesis: str) -> float:
    """Computes Character Error Rate (CER) on normalized text."""
    ref_clean = " ".join(reference.lower().split())
    hyp_clean = " ".join(hypothesis.lower().split())
    if not ref_clean:
        return 0.0 if not hyp_clean else 1.0
    dist = levenshtein_distance(ref_clean, hyp_clean)
    return round(dist / len(ref_clean), 4)


def compute_wer(reference: str, hypothesis: str) -> float:
    """Computes Word Error Rate (WER) on whitespace-tokenized words."""
    ref_words = reference.lower().split()
    hyp_words = hypothesis.lower().split()
    if not ref_words:
        return 0.0 if not hyp_words else 1.0
    dist = levenshtein_distance(ref_words, hyp_words)
    return round(dist / len(ref_words), 4)


def render_evaluation_image(text: str) -> bytes:
    """Renders a receipt text sample onto a high-contrast 800x1000 image with legible 24px typography."""
    img = Image.new("RGB", (800, 1000), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=24)
    except TypeError:
        font = ImageFont.load_default()
    y = 60
    for line in text.split("\n"):
        draw.text((60, y), line, fill=(10, 10, 10), font=font)
        y += 45
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


async def run_evaluation() -> Dict[str, Any]:
    """Executes the full OCR and extraction evaluation protocol and returns structured metrics."""
    preprocessor = ImagePreprocessor()
    ocr_engine = get_ocr_engine()
    rule_extractor = RuleBasedExtractor()

    # 1. Evaluate Cohort A: Synthetic Ground-Truth Dataset (N=10)
    cer_values: List[float] = []
    wer_values: List[float] = []
    ocr_latencies_ms: List[float] = []
    ocr_confidences: List[float] = []
    ocr_failures = 0

    fields = [
        "merchant_name",
        "transaction_date",
        "currency",
        "subtotal",
        "tax",
        "discount",
        "total",
        "line_items",
    ]
    # Track TP (exact match), FP (extracted wrong non-null value), FN (missed ground-truth non-null value)
    stats_from_gt_text = {f: {"tp": 0, "fp": 0, "fn": 0, "failures": 0} for f in fields}
    stats_from_ocr_text = {f: {"tp": 0, "fp": 0, "fn": 0, "failures": 0} for f in fields}
    ext_confidences: List[float] = []

    for sample in SYNTHETIC_EVAL_DATASET:
        img_bytes = render_evaluation_image(sample.raw_text)
        t0 = time.perf_counter()
        try:
            proc_img, _, prep_meta = preprocessor.process(img_bytes, mime_type="image/png")
            ocr_res: OCRResult = ocr_engine.extract(proc_img)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            ocr_latencies_ms.append(round(elapsed_ms, 2))
            ocr_confidences.append(float(ocr_res.average_confidence))
            cer_values.append(compute_cer(sample.raw_text, ocr_res.full_text))
            wer_values.append(compute_wer(sample.raw_text, ocr_res.full_text))
        except Exception:
            ocr_failures += 1
            ocr_res = OCRResult(
                engine_name="failed",
                language="eng",
                full_text="",
                words=[],
                average_confidence=0.0,
                word_count=0,
                duration_ms=0,
            )

        # Evaluate RuleBasedExtractor on (1) ground-truth text and (2) actual OCR text
        for mode, text_input, tracker in [
            ("ground_truth_text", sample.raw_text, stats_from_gt_text),
            ("ocr_pipeline_text", ocr_res.full_text, stats_from_ocr_text),
        ]:
            ext_out = await rule_extractor.extract(
                ocr_text=text_input,
                word_boxes=[],
                metadata={},
            )
            if mode == "ground_truth_text":
                val = FinancialValidator.validate(ext_out.financial, ext_out.line_items)
                conf = ConfidenceEvaluator.evaluate(
                    ext_out, val, text_input, ocr_res.average_confidence, is_fallback=True
                )
                ext_confidences.append(conf)

            # Check each field
            checks = {
                "merchant_name": (
                    (ext_out.merchant.name or "").strip().lower() == sample.merchant_name.strip().lower(),
                    ext_out.merchant.name is not None,
                    True,
                ),
                "transaction_date": (
                    (ext_out.transaction.date or "") == sample.transaction_date,
                    ext_out.transaction.date is not None,
                    True,
                ),
                "currency": (
                    (ext_out.transaction.currency or "").upper() == sample.currency.upper(),
                    ext_out.transaction.currency is not None,
                    True,
                ),
                "subtotal": (
                    ext_out.financial.subtotal == sample.subtotal,
                    ext_out.financial.subtotal is not None,
                    True,
                ),
                "tax": (
                    ext_out.financial.tax == sample.tax,
                    ext_out.financial.tax is not None,
                    True,
                ),
                "discount": (
                    (ext_out.financial.discount or Decimal("0.00")) == sample.discount,
                    ext_out.financial.discount is not None or sample.discount == Decimal("0.00"),
                    sample.discount > Decimal("0.00"),
                ),
                "total": (
                    ext_out.financial.total == sample.total,
                    ext_out.financial.total is not None,
                    True,
                ),
                "line_items": (
                    len(ext_out.line_items) == len(sample.line_items)
                    and sum((i.line_total for i in ext_out.line_items), Decimal("0.00"))
                    == sum((i["line_total"] for i in sample.line_items), Decimal("0.00")),
                    len(ext_out.line_items) > 0,
                    True,
                ),
            }

            for f_name, (is_match, has_pred, has_gt) in checks.items():
                if is_match:
                    tracker[f_name]["tp"] += 1
                else:
                    tracker[f_name]["failures"] += 1
                    if has_pred:
                        tracker[f_name]["fp"] += 1
                    if has_gt:
                        tracker[f_name]["fn"] += 1

    def summarize_field_metrics(tracker: dict, total_n: int) -> dict:
        out = {}
        for f_name, d in tracker.items():
            tp, fp, fn, fails = d["tp"], d["fp"], d["fn"], d["failures"]
            acc = round(tp / total_n, 4) if total_n else 0.0
            prec = round(tp / (tp + fp), 4) if (tp + fp) > 0 else 0.0
            rec = round(tp / (tp + fn), 4) if (tp + fn) > 0 else 0.0
            f1 = round((2 * prec * rec) / (prec + rec), 4) if (prec + rec) > 0 else 0.0
            out[f_name] = {
                "exact_match_accuracy": acc,
                "precision": prec,
                "recall": rec,
                "f1": f1,
                "failure_count": fails,
                "sample_count": total_n,
            }
        return out

    # 2. Evaluate Cohort B: Real-World Unlabelled Upstream Images (if present)
    upstream_dir = Path("C:/dev/receipt-ocr/images")
    if not upstream_dir.exists():
        upstream_dir = Path("/tmp/upstream_images")
    upstream_results = []
    if upstream_dir.exists():
        for img_path in sorted(upstream_dir.glob("*.*")):
            if img_path.suffix.lower() not in (".jpg", ".jpeg", ".png"):
                continue
            raw_bytes = img_path.read_bytes()
            t0 = time.perf_counter()
            proc_img, _, prep_meta = preprocessor.process(raw_bytes, mime_type="image/jpeg")
            ocr_res = ocr_engine.extract(proc_img)
            total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            ext_out = await rule_extractor.extract(
                ocr_text=ocr_res.full_text,
                word_boxes=[],
                metadata={},
            )
            val = FinancialValidator.validate(ext_out.financial, ext_out.line_items)
            conf = ConfidenceEvaluator.evaluate(
                ext_out, val, ocr_res.full_text, ocr_res.average_confidence, is_fallback=True
            )
            upstream_results.append(
                {
                    "filename": img_path.name,
                    "file_size_bytes": len(raw_bytes),
                    "ocr_engine": ocr_res.engine_name,
                    "total_latency_ms": total_ms,
                    "word_count": ocr_res.word_count,
                    "heuristic_ocr_confidence_uncalibrated": round(float(ocr_res.average_confidence), 2),
                    "heuristic_extraction_confidence_uncalibrated": round(float(conf), 4),
                    "arithmetic_consistent": val.arithmetic_consistent,
                    "extracted_total": str(ext_out.financial.total),
                    "cer": "NOT EVALUATED (No verified ground-truth transcription exists)",
                    "wer": "NOT EVALUATED (No verified ground-truth transcription exists)",
                    "field_accuracy": "NOT EVALUATED (No verified ground-truth labels exist)",
                }
            )

    n_synth = len(SYNTHETIC_EVAL_DATASET)
    report = {
        "evaluation_version": "1.0",
        "ocr_engine_active": getattr(ocr_engine, "name", ocr_engine.__class__.__name__),
        "cohort_a_synthetic_ground_truth": {
            "sample_count": n_synth,
            "provenance": "Deterministic programmatic evaluation suite rendered via Pillow (separate from unit-test fixtures)",
            "ocr_metrics": {
                "mean_cer": round(sum(cer_values) / len(cer_values), 4) if cer_values else None,
                "mean_wer": round(sum(wer_values) / len(wer_values), 4) if wer_values else None,
                "mean_latency_ms": round(sum(ocr_latencies_ms) / len(ocr_latencies_ms), 2)
                if ocr_latencies_ms
                else None,
                "ocr_failure_rate": round(ocr_failures / n_synth, 4),
                "mean_heuristic_ocr_confidence_uncalibrated": round(
                    sum(ocr_confidences) / len(ocr_confidences), 2
                )
                if ocr_confidences
                else None,
            },
            "extraction_metrics_on_ground_truth_text": summarize_field_metrics(stats_from_gt_text, n_synth),
            "extraction_metrics_end_to_end_ocr_to_extractor": summarize_field_metrics(
                stats_from_ocr_text, n_synth
            ),
            "mean_heuristic_extraction_confidence_uncalibrated": round(
                sum(ext_confidences) / len(ext_confidences), 4
            )
            if ext_confidences
            else None,
        },
        "cohort_b_upstream_unlabelled_samples": {
            "sample_count": len(upstream_results),
            "provenance": "bhimrazy/receipt-ocr images/ directory (MIT License, Copyright (c) 2025 Bhimraj Yadav)",
            "ground_truth_available": False,
            "samples": upstream_results,
        },
        "cohort_c_commercial_llm_provider": {
            "provider": "OpenAIExtractor (gpt-4o-mini)",
            "status": "NOT EVALUATED (Offline evaluation mode; no paid external API calls executed)",
        },
    }
    return report


if __name__ == "__main__":
    results = asyncio.run(run_evaluation())
    print(json.dumps(results, indent=2))
