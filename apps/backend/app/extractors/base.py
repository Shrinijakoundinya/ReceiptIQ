"""Abstract base interface for receipt extraction engines."""

from abc import ABC, abstractmethod
from typing import Any, Dict, List
from app.schemas.extraction import ExtractedReceiptData


class ExtractionError(Exception):
    """Base exception for receipt extraction errors."""
    pass


class ExtractionTimeoutError(ExtractionError):
    """Raised when an extraction provider times out."""
    pass


class ExtractionRateLimitError(ExtractionError):
    """Raised when an LLM provider returns a rate limit (HTTP 429)."""
    pass


class ExtractionAuthError(ExtractionError):
    """Raised when an API key is missing, unauthorized, or invalid."""
    pass


class ExtractionParsingError(ExtractionError):
    """Raised when the provider response cannot be parsed into valid schema."""
    pass


class BaseReceiptExtractor(ABC):
    """Abstract interface for all receipt extractors (LLM and rule-based)."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Name of the extractor."""
        pass

    @property
    @abstractmethod
    def is_fallback(self) -> bool:
        """Whether this extractor is a deterministic rule-based fallback."""
        pass

    @abstractmethod
    async def extract(
        self,
        ocr_text: str,
        word_boxes: List[Dict[str, Any]],
        metadata: Dict[str, Any],
    ) -> ExtractedReceiptData:
        """Extract structured receipt data from OCR text and bounding boxes.

        Args:
            ocr_text: Raw OCR extracted text.
            word_boxes: List of word bounding boxes with confidence scores.
            metadata: Additional metadata (page count, engine, image info).

        Returns:
            ExtractedReceiptData containing merchant, transaction, financial,
            and line item fields.
        """
        pass
