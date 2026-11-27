import uuid
from decimal import Decimal
from typing import Optional, TYPE_CHECKING
from sqlalchemy import (
    Boolean,
    ForeignKey,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.receipt import Receipt


class ReceiptExtraction(Base):
    """Persisted structured AI/heuristic extraction result for a receipt."""

    __tablename__ = "receipt_extractions"

    receipt_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("receipts.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    extractor_name: Mapped[str] = mapped_column(String(64), nullable=False)
    is_fallback: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    
    merchant_data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    transaction_data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    financial_data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    line_items_data: Mapped[list] = mapped_column(JSONB, nullable=False)
    validation_results: Mapped[dict] = mapped_column(JSONB, nullable=False)
    
    overall_confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4), default=0.0, nullable=False)
    raw_response: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    receipt: Mapped["Receipt"] = relationship("Receipt", back_populates="extraction")
