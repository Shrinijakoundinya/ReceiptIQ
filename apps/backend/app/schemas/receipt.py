import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field

from app.models.receipt import ProcessingStatus
from app.ocr.base import OCRWordBox


class ReceiptFileResponse(BaseModel):
    """Uploaded physical file associated with a receipt."""

    id: uuid.UUID
    original_filename: str
    file_size_bytes: int
    mime_type: str
    file_hash_sha256: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReceiptResponse(BaseModel):
    """Full representation of a receipt entity."""

    id: uuid.UUID
    status: ProcessingStatus
    currency: str
    merchant_name: Optional[str] = None
    merchant_address: Optional[str] = None
    transaction_date: Optional[date] = None
    transaction_time: Optional[time] = None
    subtotal: Optional[Decimal] = None
    tax: Optional[Decimal] = None
    tip: Optional[Decimal] = None
    discount: Optional[Decimal] = None
    total_amount: Optional[Decimal] = None
    confidence_score: Optional[Decimal] = None
    category: Optional[str] = None
    category_id: Optional[uuid.UUID] = None
    raw_ocr_text: Optional[str] = None
    files: List[ReceiptFileResponse] = []
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReceiptListResponse(BaseModel):
    """Paginated list of receipt records."""

    items: List[ReceiptResponse]
    total: int
    limit: int
    offset: int


class ReceiptUploadResponse(BaseModel):
    """Confirmation payload returned upon successful file ingestion."""

    receipt_id: uuid.UUID
    file_id: uuid.UUID
    status: ProcessingStatus
    original_filename: str
    mime_type: str
    file_size_bytes: int
    file_hash_sha256: str
    message: str = "Receipt uploaded and securely validated successfully."


class ReceiptProcessResponse(BaseModel):
    """Result returned after running preprocessing and OCR pipeline."""

    receipt_id: uuid.UUID
    status: ProcessingStatus
    ocr_engine: str
    word_count: int
    average_confidence: float
    duration_ms: int
    message: str = "Receipt image preprocessed and OCR extraction completed successfully."


class ReceiptOCRResponse(BaseModel):
    """Detailed OCR extraction output including word bounding boxes."""

    receipt_id: uuid.UUID
    engine_name: str
    language: str
    word_count: int
    average_confidence: float
    duration_ms: int
    full_text: str
    words: List[OCRWordBox]
    metadata: dict = Field(default_factory=dict)
