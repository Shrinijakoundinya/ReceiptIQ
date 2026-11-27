"""Authenticated REST API router for CSV and JSON Financial Exports."""

from datetime import date
import json
from typing import Optional
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.receipt import ProcessingStatus
from app.models.user import User
from app.services.exports import ExportService

router = APIRouter(prefix="/exports", tags=["Exports"])


@router.get(
    "/receipts.csv",
    summary="Export filtered receipt records as CSV with formula-injection protection",
)
async def export_receipts_csv(
    start_date: Optional[date] = Query(None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="Inclusive end date (YYYY-MM-DD)"),
    category: Optional[str] = Query(None, description="Filter by category slug or name"),
    currency: Optional[str] = Query(None, description="Filter by ISO currency code"),
    status: Optional[ProcessingStatus] = Query(None, description="Filter by receipt status"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Downloads user-scoped receipt records as a UTF-8 CSV file."""
    service = ExportService(db)
    csv_content = await service.export_receipts_csv(
        user_id=current_user.id,
        start_date=start_date,
        end_date=end_date,
        category=category,
        currency=currency,
        status_filter=status,
    )
    return Response(
        content=csv_content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="receiptiq_receipts_export.csv"',
            "Cache-Control": "no-store",
        },
    )


@router.get(
    "/receipts.json",
    summary="Export filtered receipt records as structured JSON",
)
async def export_receipts_json(
    start_date: Optional[date] = Query(None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="Inclusive end date (YYYY-MM-DD)"),
    category: Optional[str] = Query(None, description="Filter by category slug or name"),
    currency: Optional[str] = Query(None, description="Filter by ISO currency code"),
    status: Optional[ProcessingStatus] = Query(None, description="Filter by receipt status"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Downloads user-scoped receipt records and currency totals as a formatted JSON document."""
    service = ExportService(db)
    payload = await service.export_receipts_json(
        user_id=current_user.id,
        start_date=start_date,
        end_date=end_date,
        category=category,
        currency=currency,
        status_filter=status,
    )
    json_bytes = json.dumps(payload, indent=2).encode("utf-8")
    return Response(
        content=json_bytes,
        media_type="application/json; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="receiptiq_receipts_export.json"',
            "Cache-Control": "no-store",
        },
    )


@router.get(
    "/summary.csv",
    summary="Export aggregated category and currency expense summary as CSV",
)
async def export_summary_csv(
    start_date: Optional[date] = Query(None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="Inclusive end date (YYYY-MM-DD)"),
    category: Optional[str] = Query(None, description="Filter by category slug or name"),
    currency: Optional[str] = Query(None, description="Filter by ISO currency code"),
    status: Optional[ProcessingStatus] = Query(
        None, description="Filter by receipt status (defaults to approved)"
    ),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Downloads user-scoped category-and-currency financial summary as a UTF-8 CSV file."""
    service = ExportService(db)
    csv_content = await service.export_summary_csv(
        user_id=current_user.id,
        start_date=start_date,
        end_date=end_date,
        category=category,
        currency=currency,
        status_filter=status,
    )
    return Response(
        content=csv_content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="receiptiq_expense_summary.csv"',
            "Cache-Control": "no-store",
        },
    )
