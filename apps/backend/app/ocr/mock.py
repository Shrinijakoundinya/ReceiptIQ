import time
from typing import List, Union
import numpy as np
from app.ocr.base import BaseOCREngine, OCRResult, OCRWordBox


class MockOCREngine(BaseOCREngine):
    """Deterministic mock OCR engine for testing and environments without native Tesseract."""

    def __init__(self, default_text: str | None = None):
        self._default_text = default_text or (
            "COFFEE SHOP\n"
            "123 MAIN STREET\n"
            "2026-11-20 09:30:00\n"
            "ESPRESSO 1 3.50\n"
            "CROISSANT 2 7.00\n"
            "SUBTOTAL 10.50\n"
            "TAX 0.84\n"
            "TOTAL 11.34"
        )

    @property
    def name(self) -> str:
        return "mock"

    def is_available(self) -> bool:
        return True

    def extract(
        self,
        image: Union[np.ndarray, bytes],
        language: str = "eng",
        psm: int = 6,
    ) -> OCRResult:
        start_time = time.perf_counter()

        words: List[OCRWordBox] = []
        lines = self._default_text.strip().splitlines()
        top_offset = 20

        for line_num, line in enumerate(lines, start=1):
            left_offset = 30
            for word in line.split():
                w_len = len(word) * 12
                words.append(
                    OCRWordBox(
                        text=word,
                        confidence=94.50,
                        left=left_offset,
                        top=top_offset,
                        width=w_len,
                        height=22,
                        line_num=line_num,
                        block_num=1,
                        page_num=1,
                    )
                )
                left_offset += w_len + 10
            top_offset += 32

        duration_ms = int((time.perf_counter() - start_time) * 1000)

        return OCRResult(
            full_text=self._default_text,
            words=words,
            word_count=len(words),
            average_confidence=94.50,
            duration_ms=max(1, duration_ms),
            engine_name=self.name,
            language=language,
            psm=psm,
            metadata={"mock_mode": True},
        )
