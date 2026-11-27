"""Unit tests for financial validator and confidence evaluator."""

from decimal import Decimal
from app.schemas.extraction import (
    ExtractedReceiptData,
    FinancialSummary,
    LineItem,
    MerchantInfo,
    TransactionInfo,
)
from app.validators.confidence import ConfidenceEvaluator
from app.validators.financial import FinancialValidator


def test_financial_validator_consistent():
    """Verify that consistent math produces is_valid=True and arithmetic_consistent=True."""
    financial = FinancialSummary(
        subtotal=Decimal("100.00"),
        tax=Decimal("10.00"),
        discount=Decimal("5.00"),
        tip=Decimal("15.00"),
        total=Decimal("120.00"),
    )
    line_items = [
        LineItem(
            description="Item A",
            quantity=Decimal("2.00"),
            unit_price=Decimal("25.00"),
            line_total=Decimal("50.00"),
        ),
        LineItem(
            description="Item B",
            quantity=Decimal("1.00"),
            unit_price=Decimal("50.00"),
            line_total=Decimal("50.00"),
        ),
    ]

    result = FinancialValidator.validate(financial, line_items)
    assert result.is_valid is True
    assert result.arithmetic_consistent is True
    assert result.discrepancy == Decimal("0.00")
    assert result.line_items_sum == Decimal("100.00")
    assert result.computed_total == Decimal("120.00")
    assert len(result.issues) == 0


def test_financial_validator_discrepancy_detected():
    """Verify that arithmetic mismatches flag errors without altering values."""
    financial = FinancialSummary(
        subtotal=Decimal("100.00"),
        tax=Decimal("10.00"),
        discount=Decimal("0.00"),
        tip=None,
        total=Decimal("150.00"),  # Error: Should be 110.00
    )
    line_items = [
        LineItem(
            description="Product",
            quantity=Decimal("1.00"),
            unit_price=Decimal("100.00"),
            line_total=Decimal("100.00"),
        )
    ]

    result = FinancialValidator.validate(financial, line_items)
    assert result.is_valid is False
    assert result.arithmetic_consistent is False
    assert result.discrepancy == Decimal("40.00")
    assert any("Reconciliation discrepancy" in issue for issue in result.issues)
    # Extracted total remains unchanged
    assert financial.total == Decimal("150.00")


def test_financial_validator_line_item_math_mismatch():
    """Verify warning when quantity * unit_price != line_total."""
    financial = FinancialSummary(total=Decimal("50.00"))
    line_items = [
        LineItem(
            description="Coffee",
            quantity=Decimal("3.00"),
            unit_price=Decimal("10.00"),
            line_total=Decimal("50.00"),  # Expected 30.00
        )
    ]

    result = FinancialValidator.validate(financial, line_items)
    assert any("Line item #1" in w for w in result.warnings)


def test_confidence_evaluator_high_score():
    """Verify high confidence when OCR is sharp, values are grounded, and arithmetic matches."""
    ocr_text = (
        "Saathi Mart\n"
        "Kathmandu\n"
        "Date: 2023-10-15\n"
        "Bread 180.00\n"
        "Milk 200.00\n"
        "CASH TOTAL: 400.00"
    )

    data = ExtractedReceiptData(
        merchant=MerchantInfo(name="Saathi Mart"),
        transaction=TransactionInfo(date="2023-10-15", currency="NPR"),
        financial=FinancialSummary(
            subtotal=Decimal("380.00"),
            tax=Decimal("20.00"),
            total=Decimal("400.00"),
        ),
        line_items=[
            LineItem(description="Bread", line_total=Decimal("180.00")),
            LineItem(description="Milk", line_total=Decimal("200.00")),
        ],
    )
    validation = FinancialValidator.validate(data.financial, data.line_items)
    confidence = ConfidenceEvaluator.evaluate(
        data=data,
        validation=validation,
        ocr_text=ocr_text,
        ocr_confidence=92.0,
        is_fallback=False,
    )

    assert 0.80 <= confidence <= 1.0


def test_confidence_evaluator_fallback_penalty():
    """Verify fallback parser applies transparent penalty."""
    ocr_text = "Some Store\nTotal: 25.00"
    data = ExtractedReceiptData(
        merchant=MerchantInfo(name="Some Store"),
        transaction=TransactionInfo(),
        financial=FinancialSummary(total=Decimal("25.00")),
        line_items=[],
    )
    validation = FinancialValidator.validate(data.financial, data.line_items)

    score_llm = ConfidenceEvaluator.evaluate(data, validation, ocr_text, 90.0, is_fallback=False)
    score_fallback = ConfidenceEvaluator.evaluate(data, validation, ocr_text, 90.0, is_fallback=True)

    assert score_fallback < score_llm
