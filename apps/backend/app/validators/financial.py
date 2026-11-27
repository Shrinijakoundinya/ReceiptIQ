"""Financial and arithmetic validation for extracted receipt data."""

from decimal import Decimal
from typing import List, Optional, Tuple
from app.schemas.extraction import (
    FinancialSummary,
    LineItem,
    ValidationResult,
)

TOLERANCE_CENTS = Decimal("0.02")


class FinancialValidator:
    """Validates line item arithmetic, tax consistency, and total reconciliation."""

    @classmethod
    def validate(
        cls,
        financial: FinancialSummary,
        line_items: List[LineItem],
    ) -> ValidationResult:
        issues: List[str] = []
        warnings: List[str] = []

        # 1. Line items arithmetic check (quantity * unit_price == line_total)
        for idx, item in enumerate(line_items, 1):
            if item.unit_price is not None:
                expected_total = (item.quantity * item.unit_price).quantize(Decimal("0.01"))
                diff = abs(expected_total - item.line_total)
                if diff > TOLERANCE_CENTS:
                    warnings.append(
                        f"Line item #{idx} ('{item.description}'): quantity {item.quantity} * unit price {item.unit_price} = {expected_total}, but extracted line total is {item.line_total}"
                    )

        # 2. Sum of line items
        line_items_sum: Optional[Decimal] = None
        if line_items:
            line_items_sum = sum(
                (item.line_total for item in line_items),
                Decimal("0.00"),
            ).quantize(Decimal("0.01"))

        # 3. Subtotal check against line items
        base_subtotal = financial.subtotal
        if base_subtotal is not None and line_items_sum is not None:
            subtotal_diff = abs(base_subtotal - line_items_sum)
            if subtotal_diff > TOLERANCE_CENTS:
                warnings.append(
                    f"Extracted subtotal ({base_subtotal}) differs from sum of line items ({line_items_sum}) by {subtotal_diff}"
                )

        # 4. Total reconciliation
        # Effective base is subtotal if available, else sum of line items if available
        effective_base = base_subtotal if base_subtotal is not None else line_items_sum

        computed_total: Optional[Decimal] = None
        discrepancy: Decimal = Decimal("0.00")
        arithmetic_consistent = True

        if effective_base is not None:
            tax = financial.tax or Decimal("0.00")
            discount = financial.discount or Decimal("0.00")
            tip = financial.tip or Decimal("0.00")

            computed_total = (effective_base + tax - discount + tip).quantize(Decimal("0.01"))
            discrepancy = abs(financial.total - computed_total).quantize(Decimal("0.01"))

            if discrepancy > TOLERANCE_CENTS:
                arithmetic_consistent = False
                issues.append(
                    f"Reconciliation discrepancy: Extracted total is {financial.total}, but calculated total is {computed_total} "
                    f"(base: {effective_base} + tax: {tax} - discount: {discount} + tip: {tip}). Difference: {discrepancy}"
                )
        else:
            warnings.append(
                "Neither subtotal nor line items were available to perform independent total reconciliation"
            )

        # Check for zero or negative total without explanation
        if financial.total <= Decimal("0.00"):
            issues.append(f"Extracted total {financial.total} is zero or negative")

        is_valid = len(issues) == 0

        return ValidationResult(
            is_valid=is_valid,
            arithmetic_consistent=arithmetic_consistent,
            line_items_sum=line_items_sum,
            computed_total=computed_total,
            discrepancy=discrepancy,
            issues=issues,
            warnings=warnings,
        )
