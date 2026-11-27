import io
import shutil
import time
from typing import List, Union
import cv2
import numpy as np
from PIL import Image
import pytesseract

from app.core.config import settings
from app.core.exceptions import ProcessingError
from app.ocr.base import BaseOCREngine, OCRResult, OCRWordBox


class TesseractOCREngine(BaseOCREngine):
    """Production Tesseract OCR engine utilizing image_to_data for word-level precision."""

    def __init__(self, tesseract_cmd: str = settings.TESSERACT_CMD):
        self._tesseract_cmd = tesseract_cmd
        if self._tesseract_cmd and shutil.which(self._tesseract_cmd):
            pytesseract.pytesseract.tesseract_cmd = self._tesseract_cmd

    @property
    def name(self) -> str:
        return "tesseract"

    def is_available(self) -> bool:
        """Check if Tesseract binary is executable on the system PATH."""
        return shutil.which(self._tesseract_cmd) is not None

    def _prepare_image(self, image: Union[np.ndarray, bytes]) -> Image.Image:
        """Ensure input is converted to a clean PIL Image for pytesseract."""
        if isinstance(image, bytes):
            return Image.open(io.BytesIO(image))
        elif isinstance(image, np.ndarray):
            # If 2D (grayscale or binarized)
            if len(image.shape) == 2:
                return Image.fromarray(image)
            # If 3D BGR
            elif len(image.shape) == 3 and image.shape[2] == 3:
                rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
                return Image.fromarray(rgb)
            return Image.fromarray(image)
        else:
            raise ProcessingError(f"Unsupported image type for OCR: {type(image)}")

    def extract(
        self,
        image: Union[np.ndarray, bytes],
        language: str = settings.DEFAULT_OCR_LANGUAGE,
        psm: int = settings.DEFAULT_OCR_PSM,
    ) -> OCRResult:
        """Extract structured text, bounding boxes, and word confidences from image."""
        if not self.is_available():
            raise ProcessingError(
                f"Tesseract OCR binary '{self._tesseract_cmd}' is not installed or not found on PATH. "
                "Please install Tesseract-OCR or run in the container environment."
            )

        start_time = time.perf_counter()
        pil_image = self._prepare_image(image)

        config = f"--psm {psm}"

        try:
            data = pytesseract.image_to_data(
                pil_image,
                lang=language,
                config=config,
                output_type=pytesseract.Output.DICT,
            )
        except Exception as exc:
            raise ProcessingError(f"Tesseract execution failed: {exc}")

        words: List[OCRWordBox] = []
        full_text_lines: List[str] = []
        current_line: List[str] = []
        last_line_key = None
        total_conf = 0.0

        n_boxes = len(data.get("text", []))
        for i in range(n_boxes):
            raw_text = str(data["text"][i]).strip()
            if not raw_text:
                continue

            try:
                conf = float(data["conf"][i])
            except (ValueError, TypeError):
                conf = -1.0

            # Tesseract uses -1 for block/structural entries with no character confidence
            if conf < 0.0:
                continue

            line_num = int(data.get("line_num", [0])[i])
            par_num = int(data.get("par_num", [0])[i])
            block_num = int(data.get("block_num", [0])[i])
            page_num = int(data.get("page_num", [1])[i])
            left = int(data.get("left", [0])[i])
            top = int(data.get("top", [0])[i])
            width = int(data.get("width", [0])[i])
            height = int(data.get("height", [0])[i])

            # Track composite (page, block, paragraph, line) key for accurate line breaks
            line_key = (page_num, block_num, par_num, line_num)
            if last_line_key is not None and line_key != last_line_key:
                if current_line:
                    full_text_lines.append(" ".join(current_line))
                    current_line = []
            last_line_key = line_key
            current_line.append(raw_text)

            word_box = OCRWordBox(
                text=raw_text,
                confidence=round(conf, 2),
                left=max(0, left),
                top=max(0, top),
                width=max(0, width),
                height=max(0, height),
                line_num=line_num,
                block_num=block_num,
                page_num=page_num,
            )
            words.append(word_box)
            total_conf += conf

        if current_line:
            full_text_lines.append(" ".join(current_line))

        full_text = "\n".join(full_text_lines)
        word_count = len(words)
        avg_conf = round(total_conf / word_count, 2) if word_count > 0 else 0.0
        duration_ms = int((time.perf_counter() - start_time) * 1000)

        return OCRResult(
            full_text=full_text,
            words=words,
            word_count=word_count,
            average_confidence=avg_conf,
            duration_ms=duration_ms,
            engine_name=self.name,
            language=language,
            psm=psm,
            metadata={
                "tesseract_version": str(pytesseract.get_tesseract_version())
                if self.is_available()
                else "unknown",
                "total_boxes_scanned": n_boxes,
            },
        )
