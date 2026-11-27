"""Factory to initialize and select appropriate receipt extractor."""

from typing import Optional
from app.core.config import settings
from app.extractors.base import BaseReceiptExtractor
from app.extractors.mock import MockLLMExtractor
from app.extractors.openai import OpenAIExtractor
from app.extractors.rule_based import RuleBasedExtractor


def get_extractor(engine_type: Optional[str] = None) -> BaseReceiptExtractor:
    """Returns an extractor instance based on configuration or explicit parameter.

    Modes:
      - "auto": Checks if OPENAI_API_KEY is configured. If yes, uses OpenAIExtractor,
                otherwise defaults to RuleBasedExtractor.
      - "openai": OpenAIExtractor (raises if key missing).
      - "rule_based": Deterministic RuleBasedExtractor.
      - "mock": MockLLMExtractor.
    """
    selected = (engine_type or settings.EXTRACTION_PROVIDER).lower()

    if selected == "auto":
        if settings.OPENAI_API_KEY:
            return OpenAIExtractor()
        return RuleBasedExtractor()

    if selected in ("openai", "llm"):
        return OpenAIExtractor()

    if selected in ("rule_based", "regex", "fallback"):
        return RuleBasedExtractor()

    if selected == "mock":
        return MockLLMExtractor()

    # Default fallback
    return RuleBasedExtractor()
