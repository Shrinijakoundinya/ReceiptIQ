"""Unit tests for MockLLMExtractor, OpenAIExtractor error modes, and RuleBasedExtractor."""

from decimal import Decimal
import pytest

from app.extractors.base import (
    ExtractionAuthError,
    ExtractionParsingError,
    ExtractionRateLimitError,
    ExtractionTimeoutError,
)
from app.extractors.mock import MockLLMExtractor
from app.extractors.openai import OpenAIExtractor
from app.extractors.rule_based import RuleBasedExtractor


@pytest.mark.asyncio
async def test_mock_extractor_success():
    extractor = MockLLMExtractor(mode="valid")
    data = await extractor.extract("sample text", [], {})
    assert data.merchant.name == "Saathi Mart"
    assert data.financial.total == Decimal("400.00")
    assert len(data.line_items) == 2


@pytest.mark.asyncio
async def test_mock_extractor_error_modes():
    with pytest.raises(ExtractionTimeoutError):
        await MockLLMExtractor(mode="timeout").extract("", [], {})

    with pytest.raises(ExtractionRateLimitError):
        await MockLLMExtractor(mode="rate_limit").extract("", [], {})

    with pytest.raises(ExtractionAuthError):
        await MockLLMExtractor(mode="auth_error").extract("", [], {})

    with pytest.raises(ExtractionParsingError):
        await MockLLMExtractor(mode="malformed").extract("", [], {})


@pytest.mark.asyncio
async def test_openai_extractor_missing_key():
    extractor = OpenAIExtractor(api_key=None)
    with pytest.raises(ExtractionAuthError, match="OPENAI_API_KEY is not configured"):
        await extractor.extract("some text", [], {})


@pytest.mark.asyncio
async def test_rule_based_extractor_sample_receipt():
    sample_ocr = (
        "Saathimart.com\n"
        "Ward No. 3, Lalitpur\n"
        "Tel: 01-5544332\n"
        "PAN: 609825420\n"
        "Bill No: INV-4491\n"
        "Date: 2023-11-20 14:30\n"
        "Wheat Bread 1 90.00 90.00\n"
        "Cow Milk 2 60.00 120.00\n"
        "Subtotal: 210.00\n"
        "VAT: 27.30\n"
        "TOTAL: 237.30\n"
        "CASH\n"
        "Thank you for shopping!\n"
    )

    extractor = RuleBasedExtractor()
    assert extractor.is_fallback is True

    result = await extractor.extract(sample_ocr, [], {})

    assert result.merchant.name == "Saathimart.com"
    assert result.merchant.tax_id == "609825420"
    assert "5544332" in (result.merchant.phone or "")
    assert result.transaction.date == "2023-11-20"
    assert result.transaction.receipt_number == "INV-4491"
    assert result.transaction.payment_method == "CASH"
    assert result.financial.total == Decimal("237.30")
    assert result.financial.subtotal == Decimal("210.00")
    assert result.financial.tax == Decimal("27.30")
    assert len(result.line_items) >= 2


@pytest.mark.asyncio
async def test_rule_based_extractor_blank_text():
    extractor = RuleBasedExtractor()
    result = await extractor.extract("", [], {})
    assert result.merchant.name is None
    assert result.financial.total == Decimal("0.00")
    assert len(result.line_items) == 0
