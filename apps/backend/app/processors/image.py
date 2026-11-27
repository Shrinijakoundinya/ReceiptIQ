import io
import time
from typing import List, Optional, Tuple, Union
import cv2
import numpy as np
from PIL import Image, ImageOps
import pypdfium2 as pdfium
from pydantic import BaseModel

from app.core.exceptions import ProcessingError


class PreprocessingConfig(BaseModel):
    """Configuration options for receipt image preprocessing."""

    enable_orientation_correction: bool = True
    target_max_dimension: int = 2400
    target_min_dimension: int = 800
    enable_denoise: bool = True
    enable_clahe: bool = True
    clahe_clip_limit: float = 2.0
    enable_deskew: bool = True
    max_deskew_angle: float = 30.0
    enable_adaptive_threshold: bool = True
    enable_perspective_warp: bool = False


class PreprocessingResult(BaseModel):
    """Output metadata and performance metrics from image preprocessing."""

    steps_applied: List[str]
    original_shape: Tuple[int, int]  # (height, width)
    final_shape: Tuple[int, int]
    deskew_angle_degrees: float = 0.0
    orientation_rotated_degrees: int = 0
    duration_ms: int
    fallback_used: bool = False


class ImagePreprocessor:
    """Modular, fault-tolerant image preprocessor for receipt OCR optimization."""

    def __init__(self, config: Optional[PreprocessingConfig] = None):
        self.config = config or PreprocessingConfig()

    def decode_input(self, input_data: Union[bytes, np.ndarray], mime_type: Optional[str] = None) -> np.ndarray:
        """Decode raw bytes (including multi-page PDF rasterization) or pass array."""
        if isinstance(input_data, np.ndarray):
            return input_data

        if not isinstance(input_data, bytes):
            raise ProcessingError("Invalid input data type for preprocessing.")

        # Handle PDF document: rasterize first page to image
        if mime_type == "application/pdf" or input_data.startswith(b"%PDF-"):
            try:
                pdf = pdfium.PdfDocument(input_data)
                if len(pdf) == 0:
                    raise ProcessingError("PDF has no pages.")
                # Render page 0 at 300 DPI (approx scale=3.125)
                page = pdf[0]
                bitmap = page.render(scale=3.0)
                pil_image = bitmap.to_pil()
                # Convert RGB PIL to BGR OpenCV
                return cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)
            except Exception as exc:
                raise ProcessingError(f"Failed to rasterize PDF page: {exc}")

        # Handle standard raster image (JPEG, PNG)
        try:
            nparr = np.frombuffer(input_data, np.uint8)
            img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            if img is None:
                raise ProcessingError("OpenCV failed to decode image bytes.")
            return img
        except Exception as exc:
            raise ProcessingError(f"Image decoding error: {exc}")

    def correct_orientation(self, raw_bytes: bytes, image: np.ndarray) -> Tuple[np.ndarray, int]:
        """Correct image rotation based on EXIF orientation metadata."""
        if not self.config.enable_orientation_correction:
            return image, 0

        rotation_deg = 0
        try:
            stream = io.BytesIO(raw_bytes)
            with Image.open(stream) as pil_img:
                exif = pil_img.getexif()
                orientation = exif.get(0x0112)  # 274 EXIF tag for Orientation

                if orientation == 3:
                    image = cv2.rotate(image, cv2.ROTATE_180)
                    rotation_deg = 180
                elif orientation == 6:
                    image = cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE)
                    rotation_deg = 90
                elif orientation == 8:
                    image = cv2.rotate(image, cv2.ROTATE_90_COUNTERCLOCKWISE)
                    rotation_deg = 270
        except Exception:
            # Orientation extraction failed, proceed without rotation
            pass

        return image, rotation_deg

    def resize_image(self, image: np.ndarray) -> Tuple[np.ndarray, bool]:
        """Normalize dimensions to maintain high OCR character clarity while capping overhead."""
        h, w = image.shape[:2]
        max_dim = max(h, w)
        min_dim = min(h, w)

        if max_dim > self.config.target_max_dimension:
            scale = self.config.target_max_dimension / float(max_dim)
            new_w, new_h = int(w * scale), int(h * scale)
            return cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA), True
        elif min_dim < self.config.target_min_dimension and min_dim > 0:
            scale = self.config.target_min_dimension / float(min_dim)
            new_w, new_h = int(w * scale), int(h * scale)
            return cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_CUBIC), True

        return image, False

    def estimate_skew_angle(self, gray: np.ndarray) -> float:
        """Estimate text skew angle using thresholded bounding box orientation."""
        try:
            # Otsu thresholding on inverted image to find text blobs
            _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
            coords = np.column_stack(np.where(thresh > 0))
            if len(coords) < 50:
                return 0.0

            angle = cv2.minAreaRect(coords)[-1]
            if angle < -45:
                angle = -(90 + angle)
            elif angle > 45:
                angle = 90 - angle
            else:
                angle = -angle

            if abs(angle) > self.config.max_deskew_angle:
                return 0.0

            return float(angle)
        except Exception:
            return 0.0

    def rotate_image(self, image: np.ndarray, angle: float) -> np.ndarray:
        """Rotate image around its center by angle degrees with border replication."""
        if abs(angle) < 0.2:
            return image

        h, w = image.shape[:2]
        center = (w // 2, h // 2)
        m = cv2.getRotationMatrix2D(center, angle, 1.0)
        return cv2.warpAffine(
            image,
            m,
            (w, h),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE,
        )

    def process(
        self,
        input_data: Union[bytes, np.ndarray],
        mime_type: Optional[str] = None,
    ) -> Tuple[np.ndarray, bytes, PreprocessingResult]:
        """Execute the end-to-end preprocessing pipeline with fault tolerance."""
        start_time = time.perf_counter()
        steps: List[str] = []
        fallback_used = False

        # 1. Decode Image
        raw_bytes = input_data if isinstance(input_data, bytes) else b""
        image = self.decode_input(input_data, mime_type)
        orig_shape = (image.shape[0], image.shape[1])
        steps.append("decode")

        # 2. Orientation Correction
        rotated_deg = 0
        if raw_bytes:
            image, rotated_deg = self.correct_orientation(raw_bytes, image)
            if rotated_deg != 0:
                steps.append(f"orientation_correction_{rotated_deg}deg")

        # 3. Resizing
        image, resized = self.resize_image(image)
        if resized:
            steps.append("resize")

        # Keep color backup in case downstream stages fail
        working_image = image.copy()

        # 4. Grayscale
        if len(working_image.shape) == 3 and working_image.shape[2] == 3:
            gray = cv2.cvtColor(working_image, cv2.COLOR_BGR2GRAY)
        else:
            gray = working_image
        steps.append("grayscale")

        # 5. Denoise
        if self.config.enable_denoise:
            try:
                # Bilateral filter preserves sharp text boundaries while removing receipt paper grain
                gray = cv2.bilateralFilter(gray, d=7, sigmaColor=50, sigmaSpace=50)
                steps.append("bilateral_denoise")
            except Exception:
                pass

        # 6. Contrast Enhancement (CLAHE)
        if self.config.enable_clahe:
            try:
                clahe = cv2.createCLAHE(
                    clipLimit=self.config.clahe_clip_limit,
                    tileGridSize=(8, 8),
                )
                gray = clahe.apply(gray)
                steps.append("clahe_contrast")
            except Exception:
                pass

        # 7. Deskewing
        deskew_angle = 0.0
        if self.config.enable_deskew:
            try:
                angle = self.estimate_skew_angle(gray)
                if abs(angle) >= 0.2:
                    gray = self.rotate_image(gray, angle)
                    deskew_angle = angle
                    steps.append(f"deskew_{angle:.2f}deg")
            except Exception:
                pass

        # 8. Adaptive Thresholding
        final_image = gray
        if self.config.enable_adaptive_threshold:
            try:
                # Otsu's thresholding creates clean binarized text for Tesseract
                _, thresh = cv2.threshold(
                    gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
                )
                # Verify that thresholding did not destroy the image (not all black or all white)
                mean_val = np.mean(thresh)
                if 10.0 < mean_val < 245.0:
                    final_image = thresh
                    steps.append("otsu_threshold")
                else:
                    # Fallback to enhanced grayscale
                    final_image = gray
                    steps.append("threshold_skipped_low_contrast")
            except Exception:
                final_image = gray

        # Encode processed image to PNG bytes for storage and API transmission
        success, encoded_buf = cv2.imencode(".png", final_image)
        if not success:
            encoded_bytes = raw_bytes
            fallback_used = True
        else:
            encoded_bytes = encoded_buf.tobytes()

        duration_ms = int((time.perf_counter() - start_time) * 1000)

        result_meta = PreprocessingResult(
            steps_applied=steps,
            original_shape=orig_shape,
            final_shape=(final_image.shape[0], final_image.shape[1]),
            deskew_angle_degrees=deskew_angle,
            orientation_rotated_degrees=rotated_deg,
            duration_ms=duration_ms,
            fallback_used=fallback_used,
        )

        return final_image, encoded_bytes, result_meta


preprocessor = ImagePreprocessor()
