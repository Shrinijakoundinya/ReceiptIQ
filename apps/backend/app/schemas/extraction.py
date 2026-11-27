"""Pydantic v2 schemas for receipt AI extraction and validation."""

from datetime import datetime
from decimal import Decimal
from typing import Any, List, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class EvidenceSpan(BaseModel):
    """Supporting OCR text evidence for an extracted field."""
    text: str
    confidence: Optional[float] = None
    bbox: Optional[List[int]] = None  # [left, top, width, height]


class MerchantInfo(BaseModel):
    """Extracted merchant details."""
    name: Optional[str] = Field(default=None, description="Legal or trade name of the merchant")
    address: Optional[str] = Field(default=None, description="Store address or location")
    phone: Optional[str] = Field(default=None, description="Contact phone number")
    tax_id: Optional[str] = Field(default=None, description="Tax ID (VAT, PAN, GSTIN, EIN)")
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    evidence: Optional[str] = None


class TransactionInfo(BaseModel):
    """Extracted transaction metadata."""
    date: Optional[str] = Field(default=None, description="Transaction date in YYYY-MM-DD or standard format")
    time: Optional[str] = Field(default=None, description="Transaction time (HH:MM or HH:MM:SS)")
    currency: str = Field(default="USD", description="Currency symbol or 3-letter ISO code")
    receipt_number: Optional[str] = Field(default=None, description="Invoice, bill, or receipt sequence number")
    payment_method: Optional[str] = Field(default=None, description="Cash, Credit Card, Debit Card, UPI, etc.")
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    evidence: Optional[str] = None


class LineItem(BaseModel):
    """Individual itemized product or service on the receipt."""
    description: str = Field(description="Item name or description")
    quantity: Decimal = Field(default=Decimal("1.00"), description="Purchased quantity")
    unit_price: Optional[Decimal] = Field(default=None, description="Price per unit if specified")
    line_total: Decimal = Field(description="Extended line total amount")
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    evidence: Optional[str] = None


class FinancialSummary(BaseModel):
    """Financial totals and tax breakdown."""
    subtotal: Optional[Decimal] = Field(default=None, description="Subtotal before taxes and discounts")
    tax: Optional[Decimal] = Field(default=None, description="Total tax amount")
    discount: Optional[Decimal] = Field(default=None, description="Discounts applied")
    tip: Optional[Decimal] = Field(default=None, description="Gratuity or tip")
    total: Decimal = Field(description="Grand total charged")
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    evidence: Optional[str] = None


class ValidationResult(BaseModel):
    """Integrity and mathematical verification of extracted financial data."""
    is_valid: bool = Field(description="Overall validity flag")
    arithmetic_consistent: bool = Field(description="True if financial totals and line items balance")
    line_items_sum: Optional[Decimal] = None
    computed_total: Optional[Decimal] = None
    discrepancy: Decimal = Decimal("0.00")
    issues: List[str] = Field(default_factory=list, description="Errors or discrepancies found")
    warnings: List[str] = Field(default_factory=list, description="Non-fatal warnings")


class ExtractedReceiptData(BaseModel):
    """Raw structured data extracted by an extractor prior to validation."""
    merchant: MerchantInfo
    transaction: TransactionInfo
    financial: FinancialSummary
    line_items: List[LineItem] = Field(default_factory=list)


class ExtractionResponse(BaseModel):
    """Complete API response for a receipt extraction."""
    id: UUID
    receipt_id: UUID
    extractor_name: str
    is_fallback: bool
    merchant: MerchantInfo
    transaction: TransactionInfo
    financial: FinancialSummary
    line_items: List[LineItem]
    validation: ValidationResult
    overall_confidence: float = Field(ge=0.0, le=1.0)
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ValidationResponse(BaseModel):
    """Detailed validation status API response."""
    receipt_id: UUID
    extraction_id: UUID
    is_valid: bool
    arithmetic_consistent: bool
    line_items_sum: Optional[Decimal]
    computed_total: Optional[Decimal]
    extracted_total: Decimal
    discrepancy: Decimal
    issues: List[str]
    warnings: List[str]
    overall_confidence: float
