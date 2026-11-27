"""Pydantic v2 schemas for Human Review, Field Corrections, Audit Trail, and Categorization."""

from datetime import datetime
from decimal import Decimal
from typing import Any, List, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field

from app.schemas.extraction import (
    FinancialSummary,
    LineItem,
    MerchantInfo,
    TransactionInfo,
    ValidationResult,
)
from app.services.duplicates import DuplicateCandidate


class CategoryResponse(BaseModel):
    """Expense category taxonomy item."""
    id: UUID
    name: str
    slug: str
    description: Optional[str] = None
    color: str
    icon: Optional[str] = None
    is_system: bool

    model_config = ConfigDict(from_attributes=True)


class AuditLogResponse(BaseModel):
    """Immutable audit trail log entry."""
    id: UUID
    receipt_id: UUID
    user_id: UUID
    action: str
    field_name: Optional[str] = None
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReceiptCorrectionRequest(BaseModel):
    """Payload to update and correct extracted receipt fields."""
    merchant_name: Optional[str] = None
    merchant_address: Optional[str] = None
    transaction_date: Optional[str] = None
    transaction_time: Optional[str] = None
    currency: str = "USD"
    receipt_number: Optional[str] = None
    payment_method: Optional[str] = None
    subtotal: Optional[Decimal] = None
    tax: Optional[Decimal] = None
    discount: Optional[Decimal] = None
    tip: Optional[Decimal] = None
    total: Decimal
    line_items: List[LineItem] = Field(default_factory=list)
    category_slug: Optional[str] = None
    notes: Optional[str] = None


class ReceiptCorrectionResponse(BaseModel):
    """Result of applied human corrections with refreshed validation state."""
    id: UUID
    receipt_id: UUID
    version: int
    merchant_name: Optional[str]
    transaction_date: Optional[str]
    currency: str
    subtotal: Optional[Decimal]
    tax: Optional[Decimal]
    total: Decimal
    line_items: List[LineItem]
    changed_fields: List[str]
    validation: ValidationResult
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ApprovalRequest(BaseModel):
    """Action payload to approve a receipt."""
    notes: Optional[str] = None


class RejectionRequest(BaseModel):
    """Action payload to reject a receipt."""
    reason: str
    notes: Optional[str] = None


class ReceiptReviewSummary(BaseModel):
    """Unified comprehensive payload for the full human review interface."""
    receipt_id: UUID
    status: str
    original_filename: str
    file_id: Optional[UUID] = None
    file_url: str
    mime_type: str
    file_size_bytes: int
    
    # Active working values (derived from latest correction or original extraction)
    merchant: MerchantInfo
    transaction: TransactionInfo
    financial: FinancialSummary
    line_items: List[LineItem]
    
    validation: ValidationResult
    category: Optional[CategoryResponse] = None
    can_approve: bool
    is_corrected: bool = False
    correction_version: int = 0
    
    duplicate_candidates: List[DuplicateCandidate] = Field(default_factory=list)
    audit_trail: List[AuditLogResponse] = Field(default_factory=list)
    
    created_at: datetime
    updated_at: datetime
