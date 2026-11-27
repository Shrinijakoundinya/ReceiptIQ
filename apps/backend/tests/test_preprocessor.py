import numpy as np
import pytest
from app.processors.image import ImagePreprocessor, PreprocessingConfig
from tests.fixtures import create_synthetic_image, create_synthetic_pdf


@pytest.fixture
def preprocessor():
    return ImagePreprocessor()


def test_preprocess_valid_image(preprocessor):
    img_bytes = create_synthetic_image("MARKET RECEIPT\nAPPLES $3.00\nBREAD $2.50")
    processed_arr, encoded_bytes, meta = preprocessor.process(img_bytes, mime_type="image/jpeg")

    assert isinstance(processed_arr, np.ndarray)
    assert len(encoded_bytes) > 0
    assert "decode" in meta.steps_applied
    assert "grayscale" in meta.steps_applied
    assert meta.duration_ms >= 0
    assert meta.final_shape[0] > 0
    assert meta.final_shape[1] > 0


def test_preprocess_pdf_rasterization(preprocessor):
    pdf_bytes = create_synthetic_pdf("OFFICIAL INVOICE\nTOTAL $120.00")
    processed_arr, encoded_bytes, meta = preprocessor.process(pdf_bytes, mime_type="application/pdf")

    assert isinstance(processed_arr, np.ndarray)
    assert len(encoded_bytes) > 0
    assert "decode" in meta.steps_applied
    assert meta.final_shape[0] > 100


def test_preprocess_blank_receipt(preprocessor):
    blank_bytes = create_synthetic_image(blank=True)
    processed_arr, encoded_bytes, meta = preprocessor.process(blank_bytes)

    assert isinstance(processed_arr, np.ndarray)
    assert meta.final_shape[0] > 0 and meta.final_shape[1] > 0


def test_preprocess_rotated_receipt(preprocessor):
    rotated_bytes = create_synthetic_image(rotation_angle=15)
    processed_arr, encoded_bytes, meta = preprocessor.process(rotated_bytes)

    assert isinstance(processed_arr, np.ndarray)
    # Check that deskew step ran or was evaluated
    assert any("deskew" in step for step in meta.steps_applied) or meta.deskew_angle_degrees != 0.0


def test_preprocess_resizing(monkeypatch):
    custom_cfg = PreprocessingConfig(target_max_dimension=400)
    proc = ImagePreprocessor(custom_cfg)

    large_bytes = create_synthetic_image(size=(1200, 1600))
    _, _, meta = proc.process(large_bytes)

    assert max(meta.final_shape) <= 400
    assert "resize" in meta.steps_applied
