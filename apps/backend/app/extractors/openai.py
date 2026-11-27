"""OpenAI-compatible LLM receipt extractor using httpx."""

import json
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional
import httpx
from pydantic import ValidationError

from app.core.config import settings
from app.extractors.base import (
    BaseReceiptExtractor,
    ExtractionAuthError,
    ExtractionParsingError,
    ExtractionRateLimitError,
    ExtractionTimeoutError,
)
from app.extractors.prompts import (
    RECEIPT_EXTRACTION_SYSTEM_PROMPT,
    build_extraction_user_prompt,
)
from app.schemas.extraction import (
    ExtractedReceiptData,
    FinancialSummary,
    LineItem,
    MerchantInfo,
    TransactionInfo,
)


class OpenAIExtractor(BaseReceiptExtractor):
    """Extractor leveraging OpenAI-compatible chat completion APIs."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[float] = None,
    ):
        self.api_key = api_key or settings.OPENAI_API_KEY
        self.base_url = (base_url or settings.OPENAI_API_BASE).rstrip("/")
        self.model = model or settings.OPENAI_MODEL
        self.timeout = timeout or settings.EXTRACTION_TIMEOUT_SECONDS

    @property
    def name(self) -> str:
        return f"openai:{self.model}"

    @property
    def is_fallback(self) -> bool:
        return False

    async def extract(
        self,
        ocr_text: str,
        word_boxes: List[Dict[str, Any]],
        metadata: Dict[str, Any],
    ) -> ExtractedReceiptData:
        if not self.api_key:
            raise ExtractionAuthError("OPENAI_API_KEY is not configured")

        user_content = build_extraction_user_prompt(ocr_text, metadata)
        endpoint = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": RECEIPT_EXTRACTION_SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.0,
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(endpoint, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise ExtractionTimeoutError(f"LLM request timed out after {self.timeout}s") from exc
        except httpx.RequestError as exc:
            raise ExtractionParsingError(f"Network error connecting to LLM endpoint: {exc}") from exc

        if response.status_code == 401 or response.status_code == 403:
            raise ExtractionAuthError(f"Authentication failed: {response.text}")
        if response.status_code == 429:
            raise ExtractionRateLimitError(f"Rate limit exceeded: {response.text}")
        if response.is_error:
            raise ExtractionParsingError(f"LLM API returned error {response.status_code}: {response.text}")

        try:
            resp_json = response.json()
            message_content = resp_json["choices"][0]["message"]["content"]
            parsed_data = json.loads(message_content)
        except (KeyError, json.JSONDecodeError, IndexError) as exc:
            raise ExtractionParsingError(f"Failed to parse LLM response as JSON: {exc}") from exc

        return self._normalize_extracted_data(parsed_data)

    def _normalize_extracted_data(self, data: Dict[str, Any]) -> ExtractedReceiptData:
        """Validates and parses raw dictionary into ExtractedReceiptData with Decimal conversion."""
        try:
            merchant_raw = data.get("merchant", {})
            merchant = MerchantInfo(
                name=merchant_raw.get("name"),
                address=merchant_raw.get("address"),
                phone=merchant_raw.get("phone"),
                tax_id=merchant_raw.get("tax_id"),
                confidence=float(merchant_raw.get("confidence", 0.8)),
                evidence=merchant_raw.get("evidence"),
            )

            tx_raw = data.get("transaction", {})
            transaction = TransactionInfo(
                date=tx_raw.get("date"),
                time=tx_raw.get("time"),
                currency=tx_raw.get("currency") or "USD",
                receipt_number=tx_raw.get("receipt_number"),
                payment_method=tx_raw.get("payment_method"),
                confidence=float(tx_raw.get("confidence", 0.8)),
                evidence=tx_raw.get("evidence"),
            )

            fin_raw = data.get("financial", {})
            total_val = self._parse_decimal(fin_raw.get("total"), default=Decimal("0.00"))
            subtotal_val = self._parse_optional_decimal(fin_raw.get("subtotal"))
            tax_val = self._parse_optional_decimal(fin_raw.get("tax"))
            discount_val = self._parse_optional_decimal(fin_raw.get("discount"))
            tip_val = self._parse_optional_decimal(fin_raw.get("tip"))

            financial = FinancialSummary(
                subtotal=subtotal_val,
                tax=tax_val,
                discount=discount_val,
                tip=tip_val,
                total=total_val,
                confidence=float(fin_raw.get("confidence", 0.8)),
                evidence=fin_raw.get("evidence"),
            )

            line_items: List[LineItem] = []
            for item in data.get("line_items", []):
                item_total = self._parse_decimal(item.get("line_total"), default=Decimal("0.00"))
                item_qty = self._parse_decimal(item.get("quantity"), default=Decimal("1.00"))
                item_unit = self._parse_optional_decimal(item.get("unit_price"))
                line_items.append(
                    LineItem(
                        description=str(item.get("description", "Unknown Item")),
                        quantity=item_qty,
                        unit_price=item_unit,
                        line_total=item_total,
                        confidence=float(item.get("confidence", 0.8)),
                        evidence=item.get("evidence"),
                    )
                )

            return ExtractedReceiptData(
                merchant=merchant,
                transaction=transaction,
                financial=financial,
                line_items=line_items,
            )
        except (ValidationError, ValueError, TypeError) as exc:
            raise ExtractionParsingError(f"Extracted payload failed schema normalization: {exc}") from exc

    @staticmethod
    def _parse_decimal(value: Any, default: Decimal) -> Decimal:
        if value is None:
            return default
        try:
            cleaned = str(value).replace("$", "").replace(",", "").strip()
            return Decimal(cleaned)
        except (InvalidOperation, ValueError):
            return default

    @staticmethod
    def _parse_optional_decimal(value: Any) -> Optional[Decimal]:
        if value is None or str(value).strip() in ("", "null", "None"):
            return None
        try:
            cleaned = str(value).replace("$", "").replace(",", "").strip()
            return Decimal(cleaned)
        except (InvalidOperation, ValueError):
            return None
