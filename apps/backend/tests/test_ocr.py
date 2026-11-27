import pytest
from app.ocr.factory import get_ocr_engine
from app.ocr.mock import MockOCREngine
from app.ocr.tesseract import TesseractOCREngine
from tests.fixtures import create_synthetic_image


def test_mock_ocr_engine():
    engine = MockOCREngine()
    assert engine.name == "mock"
    assert engine.is_available() is True

    dummy_image = create_synthetic_image("COFFEE SHOP\nTOTAL 11.34")
    result = engine.extract(dummy_image)

    assert result.engine_name == "mock"
    assert result.word_count > 0
    assert result.average_confidence >= 90.0
    assert len(result.words) == result.word_count

    # Check bounding box contracts
    first_word = result.words[0]
    assert first_word.text == "COFFEE"
    assert first_word.left >= 0
    assert first_word.top >= 0
    assert first_word.width > 0
    assert first_word.height > 0
    assert first_word.line_num == 1
    assert 0.0 <= first_word.confidence <= 100.0


def test_ocr_factory_selection():
    mock_eng = get_ocr_engine("mock")
    assert isinstance(mock_eng, MockOCREngine)

    tess_eng = get_ocr_engine("tesseract")
    assert isinstance(tess_eng, TesseractOCREngine)


def test_real_tesseract_if_available():
    engine = TesseractOCREngine()
    if not engine.is_available():
        pytest.skip("Native Tesseract binary not present on host test environment.")

    # If tesseract is installed, execute real OCR extraction
    receipt_bytes = create_synthetic_image("ACME GROCERY\nMILK 2.99\nTOTAL 2.99")
    result = engine.extract(receipt_bytes)

    assert result.engine_name == "tesseract"
    assert "ACME" in result.full_text or result.word_count > 0
    assert result.duration_ms > 0
    for w in result.words:
        assert 0.0 <= w.confidence <= 100.0
        assert w.width > 0
        assert w.height > 0
