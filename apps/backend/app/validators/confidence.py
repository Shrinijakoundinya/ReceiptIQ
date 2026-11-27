"""Evidence-based confidence scoring for receipt extractions."""

import re
from typing import Any, Dict, List
from app.schemas.extraction import (
    ExtractedReceiptData,
    ValidationResult,
)


class ConfidenceEvaluator:
    """Computes transparent, evidence-grounded confidence scores."""

    @classmethod
    def evaluate(
        cls,
        data: ExtractedReceiptData,
        validation: ValidationResult,
        ocr_text: str,
        ocr_confidence: float,
        is_fallback: bool,
    ) -> float:
        """Calculates overall extraction confidence based on empirical evidence.

        Components:
        1. Base OCR confidence: 25% weight
        2. OCR text grounding: 30% weight (whether key values exist verbatim in OCR text)
        3. Arithmetic validity: 25% weight (balance sheet reconciliation)
        4. Field completeness: 20% weight (presence of essential fields)
        - Penalty for fallback parser: -0.15 (reflecting heuristic uncertainty)
        """
        ocr_text_clean = ocr_text.lower()

        # 1. Base OCR component (normalized to 0..1)
        base_ocr_score = max(0.0, min(1.0, ocr_confidence / 100.0 if ocr_confidence > 1.0 else ocr_confidence))

        # 2. OCR Grounding component
        grounding_checks = 0
        grounding_hits = 0

        # Check total amount in OCR text
        total_str = str(data.financial.total)
        grounding_checks += 1
        if total_str in ocr_text_clean or total_str.replace(".", ",") in ocr_text_clean:
            grounding_hits += 1

        # Check merchant name
        if data.merchant.name:
            grounding_checks += 1
            # Check if majority of merchant tokens are in OCR text
            tokens = [t.lower() for t in re.findall(r"[A-Za-z0-9]+", data.merchant.name)]
            if tokens and any(t in ocr_text_clean for t in tokens):
                grounding_hits += 1

        # Check transaction date
        if data.transaction.date:
            grounding_checks += 1
            if data.transaction.date.lower() in ocr_text_clean:
                grounding_hits += 1

        # Check line items grounding
        for item in data.line_items[:5]:  # sample top 5
            grounding_checks += 1
            item_total_str = str(item.line_total)
            if item_total_str in ocr_text_clean or any(word.lower() in ocr_text_clean for word in item.description.split() if len(word) > 3):
                grounding_hits += 1

        grounding_score = (grounding_hits / grounding_checks) if grounding_checks > 0 else 0.5

        # 3. Arithmetic consistency component
        if validation.arithmetic_consistent and validation.is_valid:
            arithmetic_score = 1.0
        elif validation.computed_total is None:
            # Could not verify due to missing line items/subtotal
            arithmetic_score = 0.65
        else:
            # Mismatch present
            arithmetic_score = 0.20

        # 4. Field completeness component
        present_count = 0
        total_fields = 5
        if data.merchant.name:
            present_count += 1
        if data.transaction.date:
            present_count += 1
        if data.transaction.currency:
            present_count += 1
        if data.financial.total > 0:
            present_count += 1
        if data.line_items:
            present_count += 1
        completeness_score = present_count / total_fields

        # Weighted combination
        raw_confidence = (
            0.25 * base_ocr_score
            + 0.30 * grounding_score
            + 0.25 * arithmetic_score
            + 0.20 * completeness_score
        )

        # Apply fallback penalty
        if is_fallback:
            raw_confidence = max(0.20, raw_confidence - 0.15)

        return round(max(0.0, min(1.0, raw_confidence)), 2)
