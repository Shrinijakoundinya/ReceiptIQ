from typing import Optional
from app.core.config import settings
from app.ocr.base import BaseOCREngine
from app.ocr.mock import MockOCREngine
from app.ocr.tesseract import TesseractOCREngine


def get_ocr_engine(engine_name: Optional[str] = None) -> BaseOCREngine:
    """Factory function returning the configured OCR engine backend."""
    selected = (engine_name or settings.OCR_ENGINE).lower()

    if selected == "mock":
        return MockOCREngine()

    if selected == "tesseract":
        return TesseractOCREngine()

    # "auto" detection
    tesseract = TesseractOCREngine()
    if tesseract.is_available():
        return tesseract

    return MockOCREngine()
