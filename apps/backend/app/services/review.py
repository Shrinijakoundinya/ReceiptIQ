"""Service orchestrating receipt human review, field-level corrections, and audit trail."""

from datetime import date, time
from decimal import Decimal
import logging
from typing import Any, List, Optional, Tuple
import uuid
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import ProcessingError, ResourceNotFoundError
from app.models.extraction import ReceiptExtraction
from app.models.receipt import ProcessingStatus, Receipt, ReceiptFile
from app.models.review import ExpenseCategory, ReceiptAuditLog, ReceiptCorrection
from app.schemas.extraction import (
    FinancialSummary,
    LineItem,
    MerchantInfo,
    TransactionInfo,
    ValidationResult,
)
from app.schemas.review import (
    AuditLogResponse,
    CategoryResponse,
    ReceiptCorrectionRequest,
    ReceiptCorrectionResponse,
    ReceiptReviewSummary,
)
from app.services.categorization import CategorizationService
from app.services.duplicates import DuplicateDetectionService
from app.validators.financial import FinancialValidator

logger = logging.getLogger(__name__)


class ReviewService:
    """Manages receipt human review workflows, corrections, and audit logging."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.dup_service = DuplicateDetectionService(db)
        self.cat_service = CategorizationService(db)

    async def get_review_summary(
        self,
        receipt_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
    ) -> ReceiptReviewSummary:
        """Assembles full review dashboard payload combining physical file, data, and audit trail."""
        stmt = (
            select(Receipt)
            .where(Receipt.id == receipt_id)
            .options(
                selectinload(Receipt.files),
                selectinload(Receipt.extraction),
                selectinload(Receipt.corrections),
                selectinload(Receipt.audit_logs),
                selectinload(Receipt.category_rel),
            )
        )
        if user_id:
            stmt = stmt.where(Receipt.user_id == user_id)

        res = await self.db.execute(stmt)
        receipt = res.scalar_one_or_none()
        if not receipt:
            raise ResourceNotFoundError(f"Receipt {receipt_id} not found")

        # 1. Physical file details
        receipt_file = receipt.files[0] if receipt.files else None
        original_filename = receipt_file.original_filename if receipt_file else "unknown"
        mime_type = receipt_file.mime_type if receipt_file else "application/octet-stream"
        file_size = receipt_file.file_size_bytes if receipt_file else 0
        file_id = receipt_file.id if receipt_file else None
        file_url = f"/api/v1/receipts/{receipt_id}/file"

        # 2. Latest active values (Latest correction takes precedence over raw extraction)
        latest_correction = max(receipt.corrections, key=lambda c: c.version) if receipt.corrections else None
        extraction = receipt.extraction

        if latest_correction:
            merchant = MerchantInfo(
                name=latest_correction.merchant_name,
                address=latest_correction.merchant_address,
                confidence=1.0,  # User verified
            )
            transaction = TransactionInfo(
                date=str(latest_correction.transaction_date) if latest_correction.transaction_date else None,
                time=str(latest_correction.transaction_time) if latest_correction.transaction_time else None,
                currency=latest_correction.currency,
                receipt_number=latest_correction.receipt_number,
                payment_method=latest_correction.payment_method,
                confidence=1.0,
            )
            financial = FinancialSummary(
                subtotal=latest_correction.subtotal,
                tax=latest_correction.tax,
                discount=latest_correction.discount,
                tip=latest_correction.tip,
                total=latest_correction.total,
                confidence=1.0,
            )
            line_items = [
                LineItem(
                    description=it["description"],
                    quantity=Decimal(str(it.get("quantity", "1.00"))),
                    unit_price=Decimal(str(it["unit_price"])) if it.get("unit_price") is not None else None,
                    line_total=Decimal(str(it["line_total"])),
                    confidence=1.0,
                )
                for it in latest_correction.line_items_data
            ]
            val_data = latest_correction.validation_results
            validation = ValidationResult(
                is_valid=bool(val_data.get("is_valid", False)),
                arithmetic_consistent=bool(val_data.get("arithmetic_consistent", False)),
                line_items_sum=Decimal(val_data["line_items_sum"]) if val_data.get("line_items_sum") else None,
                computed_total=Decimal(val_data["computed_total"]) if val_data.get("computed_total") else None,
                discrepancy=Decimal(str(val_data.get("discrepancy", "0.00"))),
                issues=list(val_data.get("issues", [])),
                warnings=list(val_data.get("warnings", [])),
            )
            is_corrected = True
            correction_version = latest_correction.version

        elif extraction:
            merchant = MerchantInfo(**extraction.merchant_data)
            transaction = TransactionInfo(**extraction.transaction_data)
            fin_dict = extraction.financial_data
            financial = FinancialSummary(
                subtotal=Decimal(fin_dict["subtotal"]) if fin_dict.get("subtotal") is not None else None,
                tax=Decimal(fin_dict["tax"]) if fin_dict.get("tax") is not None else None,
                discount=Decimal(fin_dict["discount"]) if fin_dict.get("discount") is not None else None,
                tip=Decimal(fin_dict["tip"]) if fin_dict.get("tip") is not None else None,
                total=Decimal(str(fin_dict["total"])),
                confidence=float(fin_dict.get("confidence", 0.0)),
                evidence=fin_dict.get("evidence"),
            )
            line_items = [
                LineItem(
                    description=it["description"],
                    quantity=Decimal(str(it.get("quantity", "1.00"))),
                    unit_price=Decimal(str(it["unit_price"])) if it.get("unit_price") is not None else None,
                    line_total=Decimal(str(it["line_total"])),
                    confidence=float(it.get("confidence", 0.0)),
                    evidence=it.get("evidence"),
                )
                for it in extraction.line_items_data
            ]
            val_data = extraction.validation_results
            validation = ValidationResult(
                is_valid=bool(val_data.get("is_valid", False)),
                arithmetic_consistent=bool(val_data.get("arithmetic_consistent", False)),
                line_items_sum=Decimal(val_data["line_items_sum"]) if val_data.get("line_items_sum") else None,
                computed_total=Decimal(val_data["computed_total"]) if val_data.get("computed_total") else None,
                discrepancy=Decimal(str(val_data.get("discrepancy", "0.00"))),
                issues=list(val_data.get("issues", [])),
                warnings=list(val_data.get("warnings", [])),
            )
            is_corrected = False
            correction_version = 0

        else:
            # Baseline from Receipt table
            merchant = MerchantInfo(name=receipt.merchant_name)
            transaction = TransactionInfo(
                date=str(receipt.transaction_date) if receipt.transaction_date else None,
                currency=receipt.currency,
            )
            financial = FinancialSummary(
                subtotal=receipt.subtotal,
                tax=receipt.tax,
                discount=receipt.discount,
                tip=receipt.tip,
                total=receipt.total_amount or Decimal("0.00"),
            )
            line_items = []
            validation = FinancialValidator.validate(financial, line_items)
            is_corrected = False
            correction_version = 0

        # 3. Categorization
        category = CategoryResponse.model_validate(receipt.category_rel) if receipt.category_rel else None

        # 4. Duplicate candidates scan
        duplicates = await self.dup_service.find_duplicates(receipt_id, user_id=receipt.user_id)

        # 5. Audit trail
        audit_trail = [AuditLogResponse.model_validate(a) for a in receipt.audit_logs]

        # 6. Approval eligibility check
        # Must be valid, have a positive total, and not be rejected
        can_approve = (
            receipt.status != ProcessingStatus.REJECTED
            and validation.is_valid
            and financial.total > Decimal("0.00")
            and len(validation.issues) == 0
        )

        return ReceiptReviewSummary(
            receipt_id=receipt.id,
            status=receipt.status.value,
            original_filename=original_filename,
            file_id=file_id,
            file_url=file_url,
            mime_type=mime_type,
            file_size_bytes=file_size,
            merchant=merchant,
            transaction=transaction,
            financial=financial,
            line_items=line_items,
            validation=validation,
            category=category,
            can_approve=can_approve,
            is_corrected=is_corrected,
            correction_version=correction_version,
            duplicate_candidates=duplicates,
            audit_trail=audit_trail,
            created_at=receipt.created_at,
            updated_at=receipt.updated_at,
        )

    async def apply_corrections(
        self,
        receipt_id: uuid.UUID,
        user_id: uuid.UUID,
        request: ReceiptCorrectionRequest,
    ) -> ReceiptCorrectionResponse:
        """Applies field corrections, recomputes validation, and persists audit logs."""
        stmt = (
            select(Receipt)
            .where(Receipt.id == receipt_id, Receipt.user_id == user_id)
            .options(
                selectinload(Receipt.corrections),
                selectinload(Receipt.category_rel),
            )
        )
        res = await self.db.execute(stmt)
        receipt = res.scalar_one_or_none()
        if not receipt:
            raise ResourceNotFoundError(f"Receipt {receipt_id} not found")

        # 1. Arithmetic & financial validation of corrected values
        fin_summary = FinancialSummary(
            subtotal=request.subtotal,
            tax=request.tax,
            discount=request.discount,
            tip=request.tip,
            total=request.total,
        )
        validation = FinancialValidator.validate(fin_summary, request.line_items)

        # 2. Detect changed fields and construct audit entries
        changed_fields: List[str] = []
        old_version = len(receipt.corrections)
        new_version = old_version + 1

        # Helper to compare and audit
        def check_field_change(field_name: str, old_val: Any, new_val: Any):
            old_s = str(old_val) if old_val is not None else ""
            new_s = str(new_val) if new_val is not None else ""
            if old_s != new_s:
                changed_fields.append(field_name)
                self.db.add(
                    ReceiptAuditLog(
                        receipt_id=receipt.id,
                        user_id=user_id,
                        action="FIELD_CORRECTION",
                        field_name=field_name,
                        old_value=old_s or None,
                        new_value=new_s or None,
                        notes=request.notes,
                    )
                )

        check_field_change("merchant_name", receipt.merchant_name, request.merchant_name)
        check_field_change("transaction_date", receipt.transaction_date, request.transaction_date)
        check_field_change("currency", receipt.currency, request.currency)
        check_field_change("total", receipt.total_amount, request.total)
        check_field_change("subtotal", receipt.subtotal, request.subtotal)
        check_field_change("tax", receipt.tax, request.tax)
        check_field_change("discount", receipt.discount, request.discount)
        check_field_change("tip", receipt.tip, request.tip)

        if request.line_items:
            changed_fields.append("line_items")
            self.db.add(
                ReceiptAuditLog(
                    receipt_id=receipt.id,
                    user_id=user_id,
                    action="LINE_ITEMS_UPDATED",
                    field_name="line_items",
                    old_value=None,
                    new_value=f"{len(request.line_items)} line items updated",
                    notes=request.notes,
                )
            )

        # 3. Handle category update if requested
        if request.category_slug:
            cat_stmt = select(ExpenseCategory).where(ExpenseCategory.slug == request.category_slug)
            new_cat = (await self.db.execute(cat_stmt)).scalar_one_or_none()
            if new_cat and receipt.category_id != new_cat.id:
                old_cat_name = receipt.category_rel.name if receipt.category_rel else "None"
                receipt.category_id = new_cat.id
                receipt.category = new_cat.name
                changed_fields.append("category")
                self.db.add(
                    ReceiptAuditLog(
                        receipt_id=receipt.id,
                        user_id=user_id,
                        action="CATEGORY_CHANGED",
                        field_name="category",
                        old_value=old_cat_name,
                        new_value=new_cat.name,
                        notes=request.notes,
                    )
                )

        # 4. Parse dates
        parsed_date: Optional[date] = None
        if request.transaction_date:
            try:
                parsed_date = date.fromisoformat(request.transaction_date)
            except ValueError:
                pass

        # 5. Create versioned ReceiptCorrection record
        line_items_list = [
            {k: (str(v) if isinstance(v, Decimal) else v) for k, v in item.model_dump().items()}
            for item in request.line_items
        ]
        val_dict = {
            k: (str(v) if isinstance(v, Decimal) else v)
            for k, v in validation.model_dump().items()
        }

        correction = ReceiptCorrection(
            receipt_id=receipt.id,
            user_id=user_id,
            version=new_version,
            merchant_name=request.merchant_name,
            merchant_address=request.merchant_address,
            transaction_date=parsed_date,
            currency=request.currency,
            receipt_number=request.receipt_number,
            payment_method=request.payment_method,
            subtotal=request.subtotal,
            tax=request.tax,
            discount=request.discount,
            tip=request.tip,
            total=request.total,
            line_items_data=line_items_list,
            changed_fields=changed_fields,
            validation_results=val_dict,
            notes=request.notes,
        )
        self.db.add(correction)

        # 6. Update receipt working values
        receipt.merchant_name = request.merchant_name
        receipt.merchant_address = request.merchant_address
        receipt.total_amount = request.total
        receipt.subtotal = request.subtotal
        receipt.tax = request.tax
        receipt.discount = request.discount
        receipt.tip = request.tip
        receipt.currency = request.currency
        if parsed_date:
            receipt.transaction_date = parsed_date
        receipt.status = ProcessingStatus.NEEDS_REVIEW

        await self.db.commit()
        await self.db.refresh(correction)

        return ReceiptCorrectionResponse(
            id=correction.id,
            receipt_id=receipt.id,
            version=correction.version,
            merchant_name=correction.merchant_name,
            transaction_date=str(correction.transaction_date) if correction.transaction_date else None,
            currency=correction.currency,
            subtotal=correction.subtotal,
            tax=correction.tax,
            total=correction.total,
            line_items=request.line_items,
            changed_fields=changed_fields,
            validation=validation,
            created_at=correction.created_at,
        )

    async def approve_receipt(
        self,
        receipt_id: uuid.UUID,
        user_id: uuid.UUID,
        notes: Optional[str] = None,
    ) -> Receipt:
        """Approves a receipt after validating that no critical discrepancies remain."""
        summary = await self.get_review_summary(receipt_id, user_id=user_id)
        if not summary.can_approve:
            issues_str = "; ".join(summary.validation.issues) or "Unresolved validation issues."
            raise ProcessingError(
                f"Cannot approve receipt {receipt_id} with unresolved discrepancies: {issues_str}"
            )

        stmt = (
            select(Receipt)
            .where(Receipt.id == receipt_id, Receipt.user_id == user_id)
            .options(selectinload(Receipt.files))
        )
        receipt = (await self.db.execute(stmt)).scalar_one()

        old_status = receipt.status.value
        receipt.status = ProcessingStatus.APPROVED

        self.db.add(
            ReceiptAuditLog(
                receipt_id=receipt.id,
                user_id=user_id,
                action="APPROVE",
                field_name="status",
                old_value=old_status,
                new_value="approved",
                notes=notes,
            )
        )
        await self.db.commit()
        # Reload with files for clean Pydantic serialization
        reload_stmt = (
            select(Receipt)
            .where(Receipt.id == receipt_id, Receipt.user_id == user_id)
            .options(selectinload(Receipt.files))
        )
        return (await self.db.execute(reload_stmt)).scalar_one()

    async def reject_receipt(
        self,
        receipt_id: uuid.UUID,
        user_id: uuid.UUID,
        reason: str,
        notes: Optional[str] = None,
    ) -> Receipt:
        """Rejects a receipt with mandatory reason and audit entry."""
        if not reason or not reason.strip():
            raise ProcessingError("Rejection reason is required")

        stmt = (
            select(Receipt)
            .where(Receipt.id == receipt_id, Receipt.user_id == user_id)
            .options(selectinload(Receipt.files))
        )
        receipt = (await self.db.execute(stmt)).scalar_one_or_none()
        if not receipt:
            raise ResourceNotFoundError(f"Receipt {receipt_id} not found")

        old_status = receipt.status.value
        receipt.status = ProcessingStatus.REJECTED

        combined_notes = f"Reason: {reason.strip()}"
        if notes:
            combined_notes += f" | Notes: {notes.strip()}"

        self.db.add(
            ReceiptAuditLog(
                receipt_id=receipt.id,
                user_id=user_id,
                action="REJECT",
                field_name="status",
                old_value=old_status,
                new_value="rejected",
                notes=combined_notes,
            )
        )
        await self.db.commit()
        # Reload with files for clean Pydantic serialization
        reload_stmt = (
            select(Receipt)
            .where(Receipt.id == receipt_id, Receipt.user_id == user_id)
            .options(selectinload(Receipt.files))
        )
        return (await self.db.execute(reload_stmt)).scalar_one()
