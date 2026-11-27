import enum
import uuid
from datetime import date, time
from decimal import Decimal
from typing import List, Optional, TYPE_CHECKING
from sqlalchemy import (
    Date,
    Enum,
    ForeignKey,
    Numeric,
    String,
    Text,
    Time,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.ocr import OCRResultModel
    from app.models.extraction import ReceiptExtraction
    from app.models.review import ExpenseCategory, ReceiptCorrection, ReceiptAuditLog


class ProcessingStatus(str, enum.Enum):
    """Lifecycle status states for receipt processing and review."""

    UPLOADED = "uploaded"
    QUEUED = "queued"
    PROCESSING = "processing"
    NEEDS_REVIEW = "needs_review"
    COMPLETED = "completed"
    APPROVED = "approved"
    REJECTED = "rejected"
    FAILED = "failed"



class Receipt(Base):
    """Core receipt record containing validated financial and transaction data."""

    __tablename__ = "receipts"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    merchant_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    merchant_address: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    transaction_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    transaction_time: Mapped[Optional[time]] = mapped_column(Time, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)

    # Decimal-safe monetary amounts (Never floating point)
    subtotal: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    tax: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    tip: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    discount: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    total_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)

    status: Mapped[ProcessingStatus] = mapped_column(
        Enum(ProcessingStatus, name="processing_status_enum", values_callable=lambda obj: [e.value for e in obj]),
        default=ProcessingStatus.UPLOADED,
        nullable=False,
        index=True,
    )
    confidence_score: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)
    category: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    category_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("expense_categories.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    raw_ocr_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    validation_notes: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="receipts")
    category_rel: Mapped[Optional["ExpenseCategory"]] = relationship("ExpenseCategory", back_populates="receipts")
    files: Mapped[List["ReceiptFile"]] = relationship(
        "ReceiptFile", back_populates="receipt", cascade="all, delete-orphan"
    )
    line_items: Mapped[List["LineItem"]] = relationship(
        "LineItem", back_populates="receipt", cascade="all, delete-orphan"
    )
    jobs: Mapped[List["ProcessingJob"]] = relationship(
        "ProcessingJob", back_populates="receipt", cascade="all, delete-orphan"
    )
    ocr_result: Mapped[Optional["OCRResultModel"]] = relationship(
        "OCRResultModel", back_populates="receipt", uselist=False, cascade="all, delete-orphan"
    )
    extraction: Mapped[Optional["ReceiptExtraction"]] = relationship(
        "ReceiptExtraction", back_populates="receipt", uselist=False, cascade="all, delete-orphan"
    )
    corrections: Mapped[List["ReceiptCorrection"]] = relationship(
        "ReceiptCorrection", back_populates="receipt", cascade="all, delete-orphan"
    )
    audit_logs: Mapped[List["ReceiptAuditLog"]] = relationship(
        "ReceiptAuditLog", back_populates="receipt", cascade="all, delete-orphan"
    )


class ReceiptFile(Base):
    """Uploaded physical file associated with a receipt."""

    __tablename__ = "receipt_files"

    receipt_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("receipts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    storage_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(nullable=False)
    file_hash_sha256: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    perceptual_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    receipt: Mapped["Receipt"] = relationship("Receipt", back_populates="files")


class LineItem(Base):
    """Itemized purchase entry on a receipt."""

    __tablename__ = "line_items"

    receipt_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("receipts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    item_name: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 3), default=1.0, nullable=True)
    unit_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    item_total: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    confidence_score: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)

    receipt: Mapped["Receipt"] = relationship("Receipt", back_populates="line_items")


class ProcessingJob(Base):
    """Job execution log tracking processing lifecycle and pipeline latency."""

    __tablename__ = "processing_jobs"

    receipt_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("receipts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[ProcessingStatus] = mapped_column(
        Enum(ProcessingStatus, name="processing_status_enum", values_callable=lambda obj: [e.value for e in obj]),
        default=ProcessingStatus.QUEUED,
        nullable=False,
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[Optional[int]] = mapped_column(nullable=True)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

    receipt: Mapped["Receipt"] = relationship("Receipt", back_populates="jobs")
