"""Extraction service orchestrating OCR evidence retrieval, AI extraction, validation, and persistence."""

from datetime import date
from decimal import Decimal
import logging
from typing import Optional
import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ProcessingError, ResourceNotFoundError
from app.extractors.base import BaseReceiptExtractor, ExtractionError
from app.extractors.factory import get_extractor
from app.extractors.rule_based import RuleBasedExtractor
from app.models.extraction import ReceiptExtraction
from app.models.ocr import OCRResultModel
from app.models.receipt import ProcessingStatus, Receipt
from app.schemas.extraction import (
    ExtractionResponse,
    FinancialSummary,
    LineItem,
    MerchantInfo,
    TransactionInfo,
    ValidationResponse,
    ValidationResult,
)
from app.validators.confidence import ConfidenceEvaluator
from app.validators.financial import FinancialValidator

logger = logging.getLogger(__name__)


class ExtractionService:
    """Orchestrates structured receipt extraction, validation, and database synchronization."""

    def __init__(self, db: AsyncSession, extractor: Optional[BaseReceiptExtractor] = None):
        self.db = db
        self.extractor = extractor or get_extractor()
        self.fallback_extractor = RuleBasedExtractor()

    async def extract_receipt(
        self,
        receipt_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
        engine_override: Optional[str] = None,
    ) -> ExtractionResponse:
        """Extracts structured financial details for an OCR-processed receipt."""
        # 1. Fetch receipt and OCR results (scoped to user)
        stmt = select(Receipt).where(Receipt.id == receipt_id)
        if user_id:
            stmt = stmt.where(Receipt.user_id == user_id)
        result = await self.db.execute(stmt)
        receipt = result.scalar_one_or_none()
        if not receipt:
            raise ResourceNotFoundError(f"Receipt {receipt_id} not found")

        ocr_stmt = select(OCRResultModel).where(OCRResultModel.receipt_id == receipt_id)
        ocr_res = await self.db.execute(ocr_stmt)
        ocr_record = ocr_res.scalar_one_or_none()

        if not ocr_record:
            raise ProcessingError(
                f"Receipt {receipt_id} has not undergone OCR extraction yet. "
                f"Call POST /api/v1/receipts/{receipt_id}/process before extraction."
            )

        # 2. Select extractor
        active_extractor = get_extractor(engine_override) if engine_override else self.extractor
        is_fallback = active_extractor.is_fallback
        extractor_name = active_extractor.name
        raw_llm_response = None

        # 3. Execute extraction with resilient fallback
        try:
            logger.info("Starting extraction for receipt %s using %s", receipt_id, extractor_name)
            extracted_data = await active_extractor.extract(
                ocr_text=ocr_record.full_text,
                word_boxes=ocr_record.words_json,
                metadata=ocr_record.metadata_json or {},
            )
        except ExtractionError as exc:
            logger.warning(
                "Extractor %s failed for receipt %s: %s. Falling back to deterministic parser.",
                extractor_name,
                receipt_id,
                exc,
            )
            active_extractor = self.fallback_extractor
            is_fallback = True
            extractor_name = f"{self.fallback_extractor.name} (fallback from {extractor_name})"
            extracted_data = await self.fallback_extractor.extract(
                ocr_text=ocr_record.full_text,
                word_boxes=ocr_record.words_json,
                metadata=ocr_record.metadata_json or {},
            )

        # 4. Perform financial and arithmetic validation
        validation = FinancialValidator.validate(
            financial=extracted_data.financial,
            line_items=extracted_data.line_items,
        )

        # 5. Compute evidence-grounded confidence
        overall_confidence = ConfidenceEvaluator.evaluate(
            data=extracted_data,
            validation=validation,
            ocr_text=ocr_record.full_text,
            ocr_confidence=float(ocr_record.average_confidence),
            is_fallback=is_fallback,
        )

        # 6. Upsert receipt extraction record
        ext_stmt = select(ReceiptExtraction).where(ReceiptExtraction.receipt_id == receipt_id)
        existing_ext = (await self.db.execute(ext_stmt)).scalar_one_or_none()

        merchant_dict = extracted_data.merchant.model_dump()
        tx_dict = extracted_data.transaction.model_dump()
        fin_dict = {
            k: (str(v) if isinstance(v, Decimal) else v)
            for k, v in extracted_data.financial.model_dump().items()
        }
        line_items_list = [
            {k: (str(v) if isinstance(v, Decimal) else v) for k, v in item.model_dump().items()}
            for item in extracted_data.line_items
        ]
        val_dict = {
            k: (str(v) if isinstance(v, Decimal) else v)
            for k, v in validation.model_dump().items()
        }

        if existing_ext:
            existing_ext.extractor_name = extractor_name
            existing_ext.is_fallback = is_fallback
            existing_ext.merchant_data = merchant_dict
            existing_ext.transaction_data = tx_dict
            existing_ext.financial_data = fin_dict
            existing_ext.line_items_data = line_items_list
            existing_ext.validation_results = val_dict
            existing_ext.overall_confidence = Decimal(str(overall_confidence))
            existing_ext.raw_response = raw_llm_response
            extraction_record = existing_ext
        else:
            extraction_record = ReceiptExtraction(
                receipt_id=receipt_id,
                extractor_name=extractor_name,
                is_fallback=is_fallback,
                merchant_data=merchant_dict,
                transaction_data=tx_dict,
                financial_data=fin_dict,
                line_items_data=line_items_list,
                validation_results=val_dict,
                overall_confidence=Decimal(str(overall_confidence)),
                raw_response=raw_llm_response,
            )
            self.db.add(extraction_record)

        # 7. Update Receipt status and top-level denormalized financial fields
        receipt.merchant_name = extracted_data.merchant.name
        receipt.merchant_address = extracted_data.merchant.address
        if extracted_data.transaction.date:
            try:
                receipt.transaction_date = date.fromisoformat(extracted_data.transaction.date)
            except ValueError:
                pass
        receipt.total_amount = extracted_data.financial.total
        receipt.subtotal = extracted_data.financial.subtotal
        receipt.tax = extracted_data.financial.tax
        receipt.discount = extracted_data.financial.discount
        receipt.tip = extracted_data.financial.tip
        receipt.currency = extracted_data.transaction.currency
        receipt.confidence_score = Decimal(str(overall_confidence))
        receipt.status = (
            ProcessingStatus.COMPLETED
            if (validation.is_valid and overall_confidence >= 0.70)
            else ProcessingStatus.NEEDS_REVIEW
        )

        await self.db.commit()
        await self.db.refresh(extraction_record)

        return self._build_extraction_response(extraction_record)

    async def get_extraction(
        self,
        receipt_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
    ) -> ExtractionResponse:
        """Retrieves existing extraction results for a receipt."""
        stmt = (
            select(ReceiptExtraction)
            .join(ReceiptExtraction.receipt)
            .where(ReceiptExtraction.receipt_id == receipt_id)
        )
        if user_id:
            stmt = stmt.where(Receipt.user_id == user_id)
        result = await self.db.execute(stmt)
        record = result.scalar_one_or_none()
        if not record:
            raise ResourceNotFoundError(f"No extraction found for receipt {receipt_id}")
        return self._build_extraction_response(record)

    async def get_validation(
        self,
        receipt_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
    ) -> ValidationResponse:
        """Retrieves validation and arithmetic consistency for an extraction."""
        stmt = (
            select(ReceiptExtraction)
            .join(ReceiptExtraction.receipt)
            .where(ReceiptExtraction.receipt_id == receipt_id)
        )
        if user_id:
            stmt = stmt.where(Receipt.user_id == user_id)
        result = await self.db.execute(stmt)
        record = result.scalar_one_or_none()
        if not record:
            raise ResourceNotFoundError(f"No extraction found for receipt {receipt_id}")

        val_data = record.validation_results
        fin_data = record.financial_data
        total_dec = Decimal(str(fin_data.get("total", "0.00")))

        return ValidationResponse(
            receipt_id=receipt_id,
            extraction_id=record.id,
            is_valid=bool(val_data.get("is_valid", False)),
            arithmetic_consistent=bool(val_data.get("arithmetic_consistent", False)),
            line_items_sum=Decimal(val_data["line_items_sum"]) if val_data.get("line_items_sum") else None,
            computed_total=Decimal(val_data["computed_total"]) if val_data.get("computed_total") else None,
            extracted_total=total_dec,
            discrepancy=Decimal(str(val_data.get("discrepancy", "0.00"))),
            issues=list(val_data.get("issues", [])),
            warnings=list(val_data.get("warnings", [])),
            overall_confidence=float(record.overall_confidence),
        )

    def _build_extraction_response(self, record: ReceiptExtraction) -> ExtractionResponse:
        """Converts database model into strongly-typed Pydantic ExtractionResponse."""
        fin_dict = record.financial_data
        financial = FinancialSummary(
            subtotal=Decimal(fin_dict["subtotal"]) if fin_dict.get("subtotal") is not None else None,
            tax=Decimal(fin_dict["tax"]) if fin_dict.get("tax") is not None else None,
            discount=Decimal(fin_dict["discount"]) if fin_dict.get("discount") is not None else None,
            tip=Decimal(fin_dict["tip"]) if fin_dict.get("tip") is not None else None,
            total=Decimal(str(fin_dict["total"])),
            confidence=float(fin_dict.get("confidence", 0.0)),
            evidence=fin_dict.get("evidence"),
        )

        line_items: list[LineItem] = []
        for it in record.line_items_data:
            line_items.append(
                LineItem(
                    description=it["description"],
                    quantity=Decimal(str(it.get("quantity", "1.00"))),
                    unit_price=Decimal(str(it["unit_price"])) if it.get("unit_price") is not None else None,
                    line_total=Decimal(str(it["line_total"])),
                    confidence=float(it.get("confidence", 0.0)),
                    evidence=it.get("evidence"),
                )
            )

        val_dict = record.validation_results
        validation = ValidationResult(
            is_valid=bool(val_dict.get("is_valid", False)),
            arithmetic_consistent=bool(val_dict.get("arithmetic_consistent", False)),
            line_items_sum=Decimal(val_dict["line_items_sum"]) if val_dict.get("line_items_sum") else None,
            computed_total=Decimal(val_dict["computed_total"]) if val_dict.get("computed_total") else None,
            discrepancy=Decimal(str(val_dict.get("discrepancy", "0.00"))),
            issues=list(val_dict.get("issues", [])),
            warnings=list(val_dict.get("warnings", [])),
        )

        return ExtractionResponse(
            id=record.id,
            receipt_id=record.receipt_id,
            extractor_name=record.extractor_name,
            is_fallback=record.is_fallback,
            merchant=MerchantInfo(**record.merchant_data),
            transaction=TransactionInfo(**record.transaction_data),
            financial=financial,
            line_items=line_items,
            validation=validation,
            overall_confidence=float(record.overall_confidence),
            created_at=record.created_at,
            updated_at=record.updated_at,
        )
