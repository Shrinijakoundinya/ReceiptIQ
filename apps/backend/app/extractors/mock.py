"""Mock receipt extractor for deterministic unit and integration tests."""

from decimal import Decimal
from typing import Any, Dict, List, Optional
from app.extractors.base import (
    BaseReceiptExtractor,
    ExtractionAuthError,
    ExtractionParsingError,
    ExtractionRateLimitError,
    ExtractionTimeoutError,
)
from app.schemas.extraction import (
    ExtractedReceiptData,
    FinancialSummary,
    LineItem,
    MerchantInfo,
    TransactionInfo,
)


class MockLLMExtractor(BaseReceiptExtractor):
    """Configurable mock extractor that mimics an LLM provider."""

    def __init__(
        self,
        mode: str = "valid",  # "valid", "timeout", "rate_limit", "auth_error", "malformed", "missing_total"
        custom_data: Optional[ExtractedReceiptData] = None,
    ):
        self.mode = mode
        self.custom_data = custom_data

    @property
    def name(self) -> str:
        return "mock:llm-v1"

    @property
    def is_fallback(self) -> bool:
        return False

    async def extract(
        self,
        ocr_text: str,
        word_boxes: List[Dict[str, Any]],
        metadata: Dict[str, Any],
    ) -> ExtractedReceiptData:
        if self.mode == "timeout":
            raise ExtractionTimeoutError("Simulated LLM timeout")
        if self.mode == "rate_limit":
            raise ExtractionRateLimitError("Simulated LLM rate limit (429)")
        if self.mode == "auth_error":
            raise ExtractionAuthError("Simulated invalid or missing API key")
        if self.mode == "malformed":
            raise ExtractionParsingError("Simulated malformed LLM JSON output")

        if self.custom_data:
            return self.custom_data

        # Default valid structured extraction
        return ExtractedReceiptData(
            merchant=MerchantInfo(
                name="Saathi Mart",
                address="Kathmandu, Nepal",
                phone="+977-1-4422334",
                tax_id="609825420",
                confidence=0.92,
                evidence="Saathimart.com PAN: 609825420",
            ),
            transaction=TransactionInfo(
                date="2023-10-15",
                time="14:32",
                currency="NPR",
                receipt_number="INV-2023-8821",
                payment_method="CASH",
                confidence=0.90,
                evidence="Bill No: INV-2023-8821 Date: 2023-10-15",
            ),
            financial=FinancialSummary(
                subtotal=Decimal("380.00"),
                tax=Decimal("20.00"),
                discount=Decimal("0.00"),
                tip=None,
                total=Decimal("400.00"),
                confidence=0.95,
                evidence="CASH TOTAL: 400.00",
            ),
            line_items=[
                LineItem(
                    description="Whole Wheat Bread",
                    quantity=Decimal("2.00"),
                    unit_price=Decimal("90.00"),
                    line_total=Decimal("180.00"),
                    confidence=0.91,
                    evidence="Whole Wheat Bread 2 90 180.00",
                ),
                LineItem(
                    description="Fresh Milk 1L",
                    quantity=Decimal("2.00"),
                    unit_price=Decimal("100.00"),
                    line_total=Decimal("200.00"),
                    confidence=0.93,
                    evidence="Fresh Milk 1L 2 100 200.00",
                ),
            ],
        )
