import uuid
from decimal import Decimal
from typing import Optional, TYPE_CHECKING
from sqlalchemy import (
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.receipt import Receipt


class OCRResultModel(Base):
    """Normalized storage for structured OCR extraction outputs and word bounding boxes."""

    __tablename__ = "ocr_results"

    receipt_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("receipts.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    engine_name: Mapped[str] = mapped_column(String(50), nullable=False)
    language: Mapped[str] = mapped_column(String(20), default="eng", nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    average_confidence: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=0.0, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    full_text: Mapped[str] = mapped_column(Text, nullable=False)
    words_json: Mapped[list] = mapped_column(JSONB, nullable=False)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

    # Relationships
    receipt: Mapped["Receipt"] = relationship("Receipt", back_populates="ocr_result")
