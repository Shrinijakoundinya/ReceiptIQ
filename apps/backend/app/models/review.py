"""SQLAlchemy models for Human Review, Field Corrections, Audit Trail, and Expense Categories."""

import uuid
from datetime import date, time
from decimal import Decimal
from typing import List, Optional, TYPE_CHECKING
from sqlalchemy import (
    Boolean,
    Date,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Time,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.receipt import Receipt
    from app.models.user import User


class ExpenseCategory(Base):
    """Categorization taxonomy for financial expense classification."""

    __tablename__ = "expense_categories"

    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    color: Mapped[str] = mapped_column(String(20), default="#6366F1", nullable=False)
    icon: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    is_system: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Relationships
    receipts: Mapped[List["Receipt"]] = relationship("Receipt", back_populates="category_rel")


class ReceiptCorrection(Base):
    """Versioned human corrections applied to an extracted receipt record."""

    __tablename__ = "receipt_corrections"

    receipt_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("receipts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    
    # Corrected header fields
    merchant_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    merchant_address: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    transaction_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    transaction_time: Mapped[Optional[time]] = mapped_column(Time, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    receipt_number: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    payment_method: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Corrected financial amounts (Strict Decimal precision)
    subtotal: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    tax: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    discount: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    tip: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    # Corrected line items and validation state
    line_items_data: Mapped[list] = mapped_column(JSONB, nullable=False)
    changed_fields: Mapped[list] = mapped_column(JSONB, nullable=False)  # List of changed field keys
    validation_results: Mapped[dict] = mapped_column(JSONB, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    receipt: Mapped["Receipt"] = relationship("Receipt", back_populates="corrections")
    user: Mapped["User"] = relationship("User")


class ReceiptAuditLog(Base):
    """Immutable audit trail entry recording user and system actions on a receipt."""

    __tablename__ = "receipt_audit_logs"

    receipt_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("receipts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    action: Mapped[str] = mapped_column(String(50), nullable=False)  # e.g., CORRECTION, APPROVE, REJECT
    field_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    old_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    new_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    receipt: Mapped["Receipt"] = relationship("Receipt", back_populates="audit_logs")
    user: Mapped["User"] = relationship("User")
