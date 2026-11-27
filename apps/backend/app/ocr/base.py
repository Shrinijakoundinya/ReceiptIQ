from abc import ABC, abstractmethod
from typing import List, Optional, Union
import numpy as np
from pydantic import BaseModel, Field


class OCRWordBox(BaseModel):
    """Bounding box, location, and confidence for an individual extracted word."""

    text: str = Field(..., description="Extracted word text")
    confidence: float = Field(..., ge=0.0, le=100.0, description="OCR confidence percentage (0-100)")
    left: int = Field(..., ge=0, description="X coordinate of top-left corner in pixels")
    top: int = Field(..., ge=0, description="Y coordinate of top-left corner in pixels")
    width: int = Field(..., ge=0, description="Width of word bounding box in pixels")
    height: int = Field(..., ge=0, description="Height of word bounding box in pixels")
    line_num: int = Field(default=0, ge=0, description="Line number within block")
    block_num: int = Field(default=0, ge=0, description="Block number within image")
    page_num: int = Field(default=1, ge=1, description="Page number")


class OCRResult(BaseModel):
    """Structured result returned by an OCR engine."""

    full_text: str = Field(..., description="Full text extracted from document")
    words: List[OCRWordBox] = Field(default_factory=list, description="Itemized words with coordinates and confidence")
    word_count: int = Field(..., description="Total count of non-whitespace words")
    average_confidence: float = Field(..., ge=0.0, le=100.0, description="Mean confidence across extracted words")
    duration_ms: int = Field(..., ge=0, description="Total extraction time in milliseconds")
    engine_name: str = Field(..., description="Name of OCR engine used")
    language: str = Field(default="eng", description="OCR language pack")
    psm: int = Field(default=6, description="Tesseract Page Segmentation Mode (PSM)")
    metadata: dict = Field(default_factory=dict, description="Additional engine metadata")


class BaseOCREngine(ABC):
    """Abstract interface for replaceable OCR engine backends."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Name identifier of the OCR engine."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Check if engine runtime binaries and models are accessible."""
        pass

    @abstractmethod
    def extract(
        self,
        image: Union[np.ndarray, bytes],
        language: str = "eng",
        psm: int = 6,
    ) -> OCRResult:
        """Execute OCR extraction and return structured word-level results."""
        pass
