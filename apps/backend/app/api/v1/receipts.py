import uuid
from decimal import Decimal
from typing import List, Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.exceptions import (
    FileTooLargeError,
    FileValidationError,
    ProcessingError,
    ReceiptIQException,
    ResourceNotFoundError,
    UnsupportedMediaTypeError,
)
from app.models import (
    ExpenseCategory,
    OCRResultModel,
    ProcessingJob,
    ProcessingStatus,
    Receipt,
    ReceiptAuditLog,
    ReceiptFile,
    User,
)
from app.ocr.base import OCRWordBox
from app.ocr.factory import get_ocr_engine
from app.processors.image import preprocessor
from app.schemas.extraction import ExtractionResponse, ValidationResponse
from app.schemas.receipt import (
    ReceiptListResponse,
    ReceiptOCRResponse,
    ReceiptProcessResponse,
    ReceiptResponse,
    ReceiptUploadResponse,
)
from app.schemas.review import (
    ApprovalRequest,
    AuditLogResponse,
    ReceiptCorrectionRequest,
    ReceiptCorrectionResponse,
    ReceiptReviewSummary,
    RejectionRequest,
)
from app.services.duplicates import DuplicateCandidate, DuplicateDetectionService
from app.services.extraction import ExtractionService
from app.services.review import ReviewService
from app.services.storage import storage_service

router = APIRouter(prefix="/receipts", tags=["Receipts"])


@router.post(
    "/upload",
    response_model=ReceiptUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Securely upload a receipt file (JPEG, PNG, PDF)",
)
async def upload_receipt(
    file: UploadFile = File(..., description="Receipt document image or PDF"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReceiptUploadResponse:
    """Accepts, validates, hashes, and persists receipt document scoped to the authenticated user."""
    try:
        content = await file.read()

        receipt_id = uuid.uuid4()

        # Execute security and integrity verification
        upload_meta = storage_service.save_file(
            receipt_id=receipt_id,
            content=content,
            original_filename=file.filename,
        )

        receipt = Receipt(
            id=receipt_id,
            user_id=current_user.id,
            status=ProcessingStatus.UPLOADED,
            currency="USD",
        )
        db.add(receipt)
        await db.flush()

        receipt_file = ReceiptFile(
            id=uuid.uuid4(),
            receipt_id=receipt.id,
            storage_path=upload_meta.storage_path,
            original_filename=upload_meta.original_filename,
            mime_type=upload_meta.mime_type,
            file_size_bytes=upload_meta.file_size_bytes,
            file_hash_sha256=upload_meta.file_hash_sha256,
            perceptual_hash=upload_meta.perceptual_hash,
        )
        db.add(receipt_file)

        # Log initial ingestion lifecycle job
        job = ProcessingJob(
            id=uuid.uuid4(),
            receipt_id=receipt.id,
            status=ProcessingStatus.UPLOADED,
            metadata_json={
                "action": "upload",
                "width": upload_meta.width,
                "height": upload_meta.height,
                "page_count": upload_meta.page_count,
            },
        )
        db.add(job)
        await db.commit()

        return ReceiptUploadResponse(
            receipt_id=receipt.id,
            file_id=receipt_file.id,
            status=receipt.status,
            original_filename=upload_meta.original_filename,
            mime_type=upload_meta.mime_type,
            file_size_bytes=upload_meta.file_size_bytes,
            file_hash_sha256=upload_meta.file_hash_sha256,
        )

    except (FileTooLargeError, UnsupportedMediaTypeError, FileValidationError) as err:
        await db.rollback()
        raise HTTPException(status_code=err.status_code, detail=err.message)
    except Exception as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Upload processing failed: {exc}",
        )


@router.get(
    "",
    response_model=ReceiptListResponse,
    summary="List receipts with pagination, status, and search filters",
)
async def list_receipts(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    status_filter: Optional[ProcessingStatus] = Query(None, alias="status"),
    search: Optional[str] = Query(None, description="Search by merchant name"),
    category: Optional[str] = Query(None, description="Filter by category slug or name"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReceiptListResponse:
    """Retrieve paginated receipt summaries scoped strictly to authenticated user."""
    query = (
        select(Receipt)
        .options(selectinload(Receipt.files))
        .where(Receipt.user_id == current_user.id)
    )
    count_query = select(func.count(Receipt.id)).where(Receipt.user_id == current_user.id)

    if status_filter:
        query = query.where(Receipt.status == status_filter)
        count_query = count_query.where(Receipt.status == status_filter)

    if search:
        search_pattern = f"%{search.strip()}%"
        query = query.where(Receipt.merchant_name.ilike(search_pattern))
        count_query = count_query.where(Receipt.merchant_name.ilike(search_pattern))

    if category:
        cat_pattern = f"%{category.strip()}%"
        query = query.where(Receipt.category.ilike(cat_pattern))
        count_query = count_query.where(Receipt.category.ilike(cat_pattern))

    query = query.order_by(Receipt.created_at.desc()).limit(limit).offset(offset)

    total_res = await db.execute(count_query)
    total = total_res.scalar_one()

    results = await db.execute(query)
    receipts = results.scalars().all()

    return ReceiptListResponse(
        items=[ReceiptResponse.model_validate(r) for r in receipts],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{receipt_id}",
    response_model=ReceiptResponse,
    summary="Retrieve receipt details by ID",
)
async def get_receipt(
    receipt_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReceiptResponse:
    """Fetch complete metadata for an individual receipt scoped to owner."""
    stmt = (
        select(Receipt)
        .options(selectinload(Receipt.files))
        .where(Receipt.id == receipt_id, Receipt.user_id == current_user.id)
    )
    result = await db.execute(stmt)
    receipt = result.scalar_one_or_none()

    if not receipt:
        raise HTTPException(status_code=404, detail="Receipt not found.")

    return ReceiptResponse.model_validate(receipt)


@router.post(
    "/{receipt_id}/process",
    response_model=ReceiptProcessResponse,
    summary="Execute image preprocessing and OCR extraction",
)
async def process_receipt(
    receipt_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReceiptProcessResponse:
    """Execute the modular OpenCV preprocessor and Tesseract OCR engine for user's receipt."""
    stmt = (
        select(Receipt)
        .options(selectinload(Receipt.files), selectinload(Receipt.ocr_result))
        .where(Receipt.id == receipt_id, Receipt.user_id == current_user.id)
    )
    res = await db.execute(stmt)
    receipt = res.scalar_one_or_none()

    if not receipt:
        raise HTTPException(status_code=404, detail="Receipt not found.")

    if not receipt.files:
        raise HTTPException(status_code=400, detail="Receipt has no associated document files.")

    primary_file = receipt.files[0]
    file_bytes = storage_service.read_file(primary_file.storage_path)

    # Transition status to PROCESSING
    receipt.status = ProcessingStatus.PROCESSING
    await db.flush()

    try:
        # Step 1: Preprocess Image
        processed_img, processed_bytes, prep_meta = preprocessor.process(
            file_bytes, mime_type=primary_file.mime_type
        )

        # Step 2: Run OCR Engine
        ocr_engine = get_ocr_engine()
        ocr_res = ocr_engine.extract(processed_img)

        # Step 3: Persist OCR Results in Database
        words_data = [w.model_dump() for w in ocr_res.words]

        if receipt.ocr_result:
            ocr_record = receipt.ocr_result
            ocr_record.engine_name = ocr_res.engine_name
            ocr_record.language = ocr_res.language
            ocr_record.word_count = ocr_res.word_count
            ocr_record.average_confidence = Decimal(str(ocr_res.average_confidence))
            ocr_record.duration_ms = ocr_res.duration_ms + prep_meta.duration_ms
            ocr_record.full_text = ocr_res.full_text
            ocr_record.words_json = words_data
            ocr_record.metadata_json = {
                "preprocessing": prep_meta.model_dump(),
                "engine_metadata": ocr_res.metadata,
            }
        else:
            ocr_record = OCRResultModel(
                id=uuid.uuid4(),
                receipt_id=receipt.id,
                engine_name=ocr_res.engine_name,
                language=ocr_res.language,
                word_count=ocr_res.word_count,
                average_confidence=Decimal(str(ocr_res.average_confidence)),
                duration_ms=ocr_res.duration_ms + prep_meta.duration_ms,
                full_text=ocr_res.full_text,
                words_json=words_data,
                metadata_json={
                    "preprocessing": prep_meta.model_dump(),
                    "engine_metadata": ocr_res.metadata,
                },
            )
            db.add(ocr_record)

        # Update core receipt entity
        receipt.raw_ocr_text = ocr_res.full_text
        receipt.confidence_score = Decimal(str(round(ocr_res.average_confidence / 100.0, 4)))

        # Route status: if average confidence is weak or no words found, mark for review
        if ocr_res.word_count == 0 or ocr_res.average_confidence < 50.0:
            receipt.status = ProcessingStatus.NEEDS_REVIEW
        else:
            receipt.status = ProcessingStatus.COMPLETED

        total_duration = ocr_res.duration_ms + prep_meta.duration_ms

        job = ProcessingJob(
            id=uuid.uuid4(),
            receipt_id=receipt.id,
            status=receipt.status,
            duration_ms=total_duration,
            metadata_json={
                "action": "ocr_process",
                "word_count": ocr_res.word_count,
                "average_confidence": ocr_res.average_confidence,
                "preprocessing_ms": prep_meta.duration_ms,
                "ocr_ms": ocr_res.duration_ms,
            },
        )
        db.add(job)
        await db.commit()

        return ReceiptProcessResponse(
            receipt_id=receipt.id,
            status=receipt.status,
            ocr_engine=ocr_res.engine_name,
            word_count=ocr_res.word_count,
            average_confidence=ocr_res.average_confidence,
            duration_ms=total_duration,
        )

    except Exception as exc:
        receipt.status = ProcessingStatus.FAILED
        failed_job = ProcessingJob(
            id=uuid.uuid4(),
            receipt_id=receipt.id,
            status=ProcessingStatus.FAILED,
            error_message=str(exc),
        )
        db.add(failed_job)
        await db.commit()
        raise HTTPException(
            status_code=500, detail=f"OCR processing failed: {exc}"
        )


@router.get(
    "/{receipt_id}/ocr",
    response_model=ReceiptOCRResponse,
    summary="Get structured OCR text and word bounding boxes",
)
async def get_receipt_ocr(
    receipt_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReceiptOCRResponse:
    """Retrieve full text, individual word coordinates, and confidence values scoped to owner."""
    chk_stmt = select(Receipt.id).where(Receipt.id == receipt_id, Receipt.user_id == current_user.id)
    owner_chk = (await db.execute(chk_stmt)).scalar_one_or_none()
    if not owner_chk:
        raise HTTPException(status_code=404, detail="Receipt not found.")

    stmt = select(OCRResultModel).where(OCRResultModel.receipt_id == receipt_id)
    res = await db.execute(stmt)
    ocr_result = res.scalar_one_or_none()

    if not ocr_result:
        raise HTTPException(
            status_code=404,
            detail="OCR output has not yet been generated for this receipt. Call POST /process first.",
        )

    words = [OCRWordBox.model_validate(w) for w in ocr_result.words_json]

    return ReceiptOCRResponse(
        receipt_id=ocr_result.receipt_id,
        engine_name=ocr_result.engine_name,
        language=ocr_result.language,
        word_count=ocr_result.word_count,
        average_confidence=float(ocr_result.average_confidence),
        duration_ms=ocr_result.duration_ms,
        full_text=ocr_result.full_text,
        words=words,
        metadata=ocr_result.metadata_json or {},
    )


@router.post(
    "/{receipt_id}/extract",
    response_model=ExtractionResponse,
    summary="Extract structured financial details using AI with deterministic fallback",
)
async def extract_receipt_data(
    receipt_id: uuid.UUID,
    engine: Optional[str] = Query(
        None,
        description="Optional extractor engine override (e.g. 'auto', 'openai', 'rule_based', 'mock')",
    ),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExtractionResponse:
    """Extracts merchant, transaction, financial, line-item details with arithmetic and evidence validation."""
    service = ExtractionService(db)
    return await service.extract_receipt(receipt_id, user_id=current_user.id, engine_override=engine)


@router.get(
    "/{receipt_id}/extraction",
    response_model=ExtractionResponse,
    summary="Retrieve structured extraction data and line items",
)
async def get_receipt_extraction(
    receipt_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExtractionResponse:
    """Retrieve the persisted extraction object for a receipt."""
    service = ExtractionService(db)
    return await service.get_extraction(receipt_id, user_id=current_user.id)


@router.get(
    "/{receipt_id}/validation",
    response_model=ValidationResponse,
    summary="Retrieve mathematical reconciliation and validation results",
)
async def get_receipt_validation(
    receipt_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ValidationResponse:
    """Retrieve validation status, arithmetic consistency, and discrepancy analysis."""
    service = ExtractionService(db)
    return await service.get_validation(receipt_id, user_id=current_user.id)


@router.get(
    "/{receipt_id}/file",
    summary="Download or stream original uploaded receipt image/PDF",
)
async def get_receipt_file(
    receipt_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Serves the raw receipt document with verified Content-Type for browser preview scoped to owner."""
    stmt = (
        select(Receipt)
        .where(Receipt.id == receipt_id, Receipt.user_id == current_user.id)
        .options(selectinload(Receipt.files))
    )
    receipt = (await db.execute(stmt)).scalar_one_or_none()
    if not receipt or not receipt.files:
        raise HTTPException(status_code=404, detail="Receipt file not found")

    file_record = receipt.files[0]
    content = storage_service.read_file(file_record.storage_path)

    return Response(
        content=content,
        media_type=file_record.mime_type,
        headers={
            "Content-Disposition": f'inline; filename="{file_record.original_filename}"',
            "Cache-Control": "private, max-age=3600",
        },
    )


@router.get(
    "/{receipt_id}/review",
    response_model=ReceiptReviewSummary,
    summary="Get full human review dashboard payload",
)
async def get_receipt_review(
    receipt_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReceiptReviewSummary:
    """Consolidated review interface data: physical file, extracted/corrected values, validation, and audit trail."""
    service = ReviewService(db)
    return await service.get_review_summary(receipt_id, user_id=current_user.id)


@router.put(
    "/{receipt_id}/correct",
    response_model=ReceiptCorrectionResponse,
    summary="Submit field-level corrections and rerun validation",
)
async def correct_receipt_fields(
    receipt_id: uuid.UUID,
    request: ReceiptCorrectionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReceiptCorrectionResponse:
    """Applies user field corrections, generates audit records, and refreshes arithmetic validation."""
    service = ReviewService(db)
    return await service.apply_corrections(receipt_id, current_user.id, request)


@router.post(
    "/{receipt_id}/approve",
    response_model=ReceiptResponse,
    summary="Approve receipt and transition status to approved",
)
async def approve_receipt(
    receipt_id: uuid.UUID,
    request: Optional[ApprovalRequest] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReceiptResponse:
    """Marks receipt approved. Blocked if critical arithmetic discrepancies remain unresolved."""
    service = ReviewService(db)
    receipt = await service.approve_receipt(receipt_id, current_user.id, request.notes if request else None)
    return ReceiptResponse.model_validate(receipt)


@router.post(
    "/{receipt_id}/reject",
    response_model=ReceiptResponse,
    summary="Reject receipt with reason and audit log",
)
async def reject_receipt(
    receipt_id: uuid.UUID,
    request: RejectionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReceiptResponse:
    """Marks receipt rejected with recorded reason."""
    service = ReviewService(db)
    receipt = await service.reject_receipt(receipt_id, current_user.id, request.reason, request.notes)
    return ReceiptResponse.model_validate(receipt)


@router.get(
    "/{receipt_id}/audit-trail",
    response_model=List[AuditLogResponse],
    summary="Retrieve immutable audit trail for a receipt",
)
async def get_receipt_audit_trail(
    receipt_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[AuditLogResponse]:
    """Retrieve chronological audit trail recording all user corrections and state changes."""
    chk_stmt = select(Receipt.id).where(Receipt.id == receipt_id, Receipt.user_id == current_user.id)
    owner_chk = (await db.execute(chk_stmt)).scalar_one_or_none()
    if not owner_chk:
        raise HTTPException(status_code=404, detail="Receipt not found.")

    stmt = (
        select(ReceiptAuditLog)
        .where(ReceiptAuditLog.receipt_id == receipt_id)
        .order_by(ReceiptAuditLog.created_at.desc())
    )
    logs = (await db.execute(stmt)).scalars().all()
    return [AuditLogResponse.model_validate(a) for a in logs]


@router.get(
    "/{receipt_id}/duplicates",
    response_model=List[DuplicateCandidate],
    summary="Check for duplicate candidates via SHA-256 and perceptual matching",
)
async def get_receipt_duplicates(
    receipt_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[DuplicateCandidate]:
    """Scans for potential duplicate receipt candidates strictly within caller's receipts."""
    service = DuplicateDetectionService(db)
    return await service.find_duplicates(receipt_id, user_id=current_user.id)


@router.patch(
    "/{receipt_id}/category",
    response_model=ReceiptResponse,
    summary="Assign or update expense category for a receipt",
)
async def set_receipt_category(
    receipt_id: uuid.UUID,
    category_slug: str = Query(..., description="Target category slug (e.g. 'groceries', 'utilities')"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReceiptResponse:
    """Assigns an expense category to a receipt and records an audit log entry."""
    stmt = (
        select(Receipt)
        .where(Receipt.id == receipt_id, Receipt.user_id == current_user.id)
        .options(selectinload(Receipt.category_rel))
    )
    receipt = (await db.execute(stmt)).scalar_one_or_none()
    if not receipt:
        raise HTTPException(status_code=404, detail="Receipt not found")

    cat_stmt = select(ExpenseCategory).where(ExpenseCategory.slug == category_slug)
    category = (await db.execute(cat_stmt)).scalar_one_or_none()
    if not category:
        raise HTTPException(status_code=400, detail=f"Category '{category_slug}' does not exist")

    old_cat_name = receipt.category_rel.name if receipt.category_rel else None
    receipt.category_id = category.id
    receipt.category = category.name

    db.add(
        ReceiptAuditLog(
            receipt_id=receipt.id,
            user_id=current_user.id,
            action="CATEGORY_CHANGED",
            field_name="category",
            old_value=old_cat_name,
            new_value=category.name,
            notes=f"Assigned category {category.name}",
        )
    )
    await db.commit()
    reload_stmt = select(Receipt).where(Receipt.id == receipt_id).options(selectinload(Receipt.files))
    reloaded_receipt = (await db.execute(reload_stmt)).scalar_one()
    return ReceiptResponse.model_validate(reloaded_receipt)
