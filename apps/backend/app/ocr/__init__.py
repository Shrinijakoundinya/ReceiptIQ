from app.ocr.base import BaseOCREngine, OCRResult, OCRWordBox
from app.ocr.factory import get_ocr_engine
from app.ocr.mock import MockOCREngine
from app.ocr.tesseract import TesseractOCREngine

__all__ = [
    "BaseOCREngine",
    "OCRResult",
    "OCRWordBox",
    "TesseractOCREngine",
    "MockOCREngine",
    "get_ocr_engine",
]
