"""Data export service generating CSV and JSON financial reports with CSV formula-injection protection."""

import csv
from datetime import date, datetime, timezone
from decimal import Decimal
import io
from typing import Any, Dict, List, Optional
import uuid
from sqlalchemy import Date, and_, cast, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.extraction import ReceiptExtraction
from app.models.receipt import ProcessingStatus, Receipt, ReceiptFile
from app.models.review import ExpenseCategory, ReceiptCorrection
from app.services.analytics import AnalyticsService, HUNDRED, ZERO, quantize_money

# Characters that trigger formula execution in Excel, Google Sheets, or LibreOffice Calc (CWE-1236)
DANGEROUS_CSV_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_text(value: Any) -> str:
    """Neutralizes spreadsheet formula injection (CWE-1236) on untrusted string fields."""
    if value is None:
        return ""
    text = str(value)
    if not text:
        return ""
    stripped = text.lstrip(" \n")
    if text.startswith(DANGEROUS_CSV_PREFIXES) or stripped.startswith(DANGEROUS_CSV_PREFIXES):
        return f"'{text}"
    return text


def format_decimal_str(value: Optional[Decimal | int | float | str]) -> str:
    """Formats a monetary amount to a fixed 2-decimal string."""
    if value is None:
        return "0.00"
    return str(quantize_money(value))


class ExportService:
    """Generates tenant-isolated CSV and JSON receipt and summary exports."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.analytics_service = AnalyticsService(db)

    async def _fetch_export_rows(
        self,
        user_id: uuid.UUID,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        category: Optional[str] = None,
        currency: Optional[str] = None,
        status_filter: Optional[ProcessingStatus] = None,
    ):
        """Fetches authoritative receipt records scoped to the authenticated user."""
        lc_cte = self.analytics_service._latest_correction_cte()
        cols = self.analytics_service._effective_columns(lc_cte)

        primary_file_cte = (
            select(
                ReceiptFile.receipt_id,
                ReceiptFile.original_filename,
            )
            .distinct(ReceiptFile.receipt_id)
            .order_by(ReceiptFile.receipt_id, ReceiptFile.created_at.asc())
            .cte("primary_files")
        )

        stmt = (
            select(
                Receipt.id.label("receipt_id"),
                Receipt.status.label("status"),
                cols["merchant"].label("merchant_name"),
                func.coalesce(lc_cte.c.merchant_address, Receipt.merchant_address).label("merchant_address"),
                func.coalesce(lc_cte.c.transaction_date, Receipt.transaction_date).label("transaction_date"),
                cols["date"].label("effective_date"),
                cols["currency"].label("currency"),
                func.coalesce(lc_cte.c.subtotal, Receipt.subtotal).label("subtotal"),
                func.coalesce(lc_cte.c.tax, Receipt.tax).label("tax"),
                func.coalesce(lc_cte.c.discount, Receipt.discount).label("discount"),
                func.coalesce(lc_cte.c.tip, Receipt.tip).label("tip"),
                cols["total"].label("total_amount"),
                cols["cat_name"].label("category_name"),
                cols["cat_slug"].label("category_slug"),
                func.coalesce(
                    lc_cte.c.receipt_number,
                    ReceiptExtraction.transaction_data["receipt_number"].astext,
                ).label("receipt_number"),
                func.coalesce(
                    lc_cte.c.payment_method,
                    ReceiptExtraction.transaction_data["payment_method"].astext,
                ).label("payment_method"),
                lc_cte.c.version.label("correction_version"),
                lc_cte.c.line_items_data.label("corrected_line_items"),
                ReceiptExtraction.line_items_data.label("extracted_line_items"),
                Receipt.confidence_score.label("confidence_score"),
                primary_file_cte.c.original_filename.label("original_filename"),
                Receipt.created_at.label("created_at"),
            )
            .select_from(Receipt)
            .outerjoin(lc_cte, lc_cte.c.receipt_id == Receipt.id)
            .outerjoin(ExpenseCategory, ExpenseCategory.id == Receipt.category_id)
            .outerjoin(ReceiptExtraction, ReceiptExtraction.receipt_id == Receipt.id)
            .outerjoin(primary_file_cte, primary_file_cte.c.receipt_id == Receipt.id)
        )

        stmt = self.analytics_service._apply_common_filters(
            stmt,
            user_id=user_id,
            cols=cols,
            start_date=start_date,
            end_date=end_date,
            category=category,
            currency=currency,
            only_approved=False,
        )

        if status_filter is not None:
            stmt = stmt.where(Receipt.status == status_filter)

        stmt = stmt.order_by(cols["date"].desc(), Receipt.created_at.desc())
        return (await self.db.execute(stmt)).all()

    async def export_receipts_csv(
        self,
        user_id: uuid.UUID,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        category: Optional[str] = None,
        currency: Optional[str] = None,
        status_filter: Optional[ProcessingStatus] = None,
    ) -> str:
        """Generates a CSV export of receipt records with formula-injection neutralization."""
        rows = await self._fetch_export_rows(
            user_id=user_id,
            start_date=start_date,
            end_date=end_date,
            category=category,
            currency=currency,
            status_filter=status_filter,
        )

        output = io.StringIO()
        writer = csv.writer(output, lineterminator="\n")

        headers = [
            "receipt_id",
            "status",
            "merchant_name",
            "merchant_address",
            "transaction_date",
            "currency",
            "subtotal",
            "tax",
            "discount",
            "tip",
            "total_amount",
            "category",
            "receipt_number",
            "payment_method",
            "is_corrected",
            "correction_version",
            "confidence_score",
            "original_filename",
            "created_at",
        ]
        writer.writerow(headers)

        for r in rows:
            status_val = r.status.value if hasattr(r.status, "value") else str(r.status)
            tx_date_str = r.transaction_date.isoformat() if r.transaction_date else ""
            is_corrected = r.correction_version is not None
            corr_ver = int(r.correction_version) if is_corrected else 0
            conf_str = f"{Decimal(str(r.confidence_score)):.4f}" if r.confidence_score is not None else ""

            writer.writerow(
                [
                    str(r.receipt_id),
                    status_val,
                    sanitize_csv_text(r.merchant_name),
                    sanitize_csv_text(r.merchant_address),
                    tx_date_str,
                    sanitize_csv_text(r.currency),
                    format_decimal_str(r.subtotal) if r.subtotal is not None else "",
                    format_decimal_str(r.tax) if r.tax is not None else "",
                    format_decimal_str(r.discount) if r.discount is not None else "",
                    format_decimal_str(r.tip) if r.tip is not None else "",
                    format_decimal_str(r.total_amount),
                    sanitize_csv_text(r.category_name),
                    sanitize_csv_text(r.receipt_number),
                    sanitize_csv_text(r.payment_method),
                    "true" if is_corrected else "false",
                    str(corr_ver),
                    conf_str,
                    sanitize_csv_text(r.original_filename),
                    r.created_at.isoformat() if r.created_at else "",
                ]
            )

        return output.getvalue()

    async def export_receipts_json(
        self,
        user_id: uuid.UUID,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        category: Optional[str] = None,
        currency: Optional[str] = None,
        status_filter: Optional[ProcessingStatus] = None,
    ) -> Dict[str, Any]:
        """Generates a structured JSON export of receipt records and per-currency totals."""
        rows = await self._fetch_export_rows(
            user_id=user_id,
            start_date=start_date,
            end_date=end_date,
            category=category,
            currency=currency,
            status_filter=status_filter,
        )

        currency_totals_map: Dict[str, Dict[str, Any]] = {}
        receipts_payload: List[Dict[str, Any]] = []

        for r in rows:
            status_val = r.status.value if hasattr(r.status, "value") else str(r.status)
            is_corrected = r.correction_version is not None
            corr_ver = int(r.correction_version) if is_corrected else 0
            line_items = r.corrected_line_items if is_corrected else (r.extracted_line_items or [])
            tot_dec = quantize_money(r.total_amount)

            curr_entry = currency_totals_map.setdefault(
                r.currency,
                {
                    "currency": r.currency,
                    "approved_total": ZERO,
                    "approved_count": 0,
                    "all_statuses_total": ZERO,
                    "record_count": 0,
                },
            )
            curr_entry["all_statuses_total"] += tot_dec
            curr_entry["record_count"] += 1
            if status_val == ProcessingStatus.APPROVED.value:
                curr_entry["approved_total"] += tot_dec
                curr_entry["approved_count"] += 1

            receipts_payload.append(
                {
                    "receipt_id": str(r.receipt_id),
                    "status": status_val,
                    "merchant_name": r.merchant_name,
                    "merchant_address": r.merchant_address,
                    "transaction_date": r.transaction_date.isoformat() if r.transaction_date else None,
                    "effective_date": r.effective_date.isoformat() if r.effective_date else None,
                    "currency": r.currency,
                    "subtotal": format_decimal_str(r.subtotal) if r.subtotal is not None else None,
                    "tax": format_decimal_str(r.tax) if r.tax is not None else None,
                    "discount": format_decimal_str(r.discount) if r.discount is not None else None,
                    "tip": format_decimal_str(r.tip) if r.tip is not None else None,
                    "total_amount": format_decimal_str(tot_dec),
                    "category": r.category_name,
                    "category_slug": r.category_slug,
                    "receipt_number": r.receipt_number,
                    "payment_method": r.payment_method,
                    "is_corrected": is_corrected,
                    "correction_version": corr_ver,
                    "confidence_score": f"{Decimal(str(r.confidence_score)):.4f}"
                    if r.confidence_score is not None
                    else None,
                    "original_filename": r.original_filename,
                    "line_items": line_items,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
            )

        currency_totals = [
            {
                "currency": code,
                "approved_total": format_decimal_str(entry["approved_total"]),
                "approved_count": entry["approved_count"],
                "all_statuses_total": format_decimal_str(entry["all_statuses_total"]),
                "record_count": entry["record_count"],
            }
            for code, entry in sorted(currency_totals_map.items())
        ]

        return {
            "schema_version": "1.0",
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "tenant_user_id": str(user_id),
            "filters": {
                "start_date": start_date.isoformat() if start_date else None,
                "end_date": end_date.isoformat() if end_date else None,
                "category": category,
                "currency": currency,
                "status": status_filter.value if status_filter else None,
            },
            "record_count": len(receipts_payload),
            "currency_totals": currency_totals,
            "receipts": receipts_payload,
        }

    async def export_summary_csv(
        self,
        user_id: uuid.UUID,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        category: Optional[str] = None,
        currency: Optional[str] = None,
        status_filter: Optional[ProcessingStatus] = None,
    ) -> str:
        """Generates a category-and-currency financial summary CSV (defaults to APPROVED receipts)."""
        effective_status = status_filter if status_filter is not None else ProcessingStatus.APPROVED

        lc_cte = self.analytics_service._latest_correction_cte()
        cols = self.analytics_service._effective_columns(lc_cte)

        stmt = (
            select(
                cols["currency"].label("currency"),
                cols["cat_name"].label("category_name"),
                func.count(Receipt.id).label("receipt_count"),
                func.coalesce(
                    func.sum(func.coalesce(lc_cte.c.subtotal, Receipt.subtotal, ZERO)),
                    ZERO,
                ).label("subtotal_sum"),
                func.coalesce(
                    func.sum(func.coalesce(lc_cte.c.tax, Receipt.tax, ZERO)),
                    ZERO,
                ).label("tax_sum"),
                func.coalesce(
                    func.sum(func.coalesce(lc_cte.c.discount, Receipt.discount, ZERO)),
                    ZERO,
                ).label("discount_sum"),
                func.coalesce(
                    func.sum(func.coalesce(lc_cte.c.tip, Receipt.tip, ZERO)),
                    ZERO,
                ).label("tip_sum"),
                func.coalesce(func.sum(cols["total"]), ZERO).label("total_sum"),
            )
            .select_from(Receipt)
            .outerjoin(lc_cte, lc_cte.c.receipt_id == Receipt.id)
            .outerjoin(ExpenseCategory, ExpenseCategory.id == Receipt.category_id)
        )

        stmt = self.analytics_service._apply_common_filters(
            stmt,
            user_id=user_id,
            cols=cols,
            start_date=start_date,
            end_date=end_date,
            category=category,
            currency=currency,
            only_approved=False,
        ).where(Receipt.status == effective_status).group_by(
            cols["currency"],
            cols["cat_name"],
        ).order_by(
            cols["currency"].asc(),
            desc(func.sum(cols["total"])),
            cols["cat_name"].asc(),
        )

        rows = (await self.db.execute(stmt)).all()

        currency_totals: Dict[str, Decimal] = {}
        for r in rows:
            currency_totals[r.currency] = currency_totals.get(r.currency, ZERO) + quantize_money(r.total_sum)

        output = io.StringIO()
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(
            [
                "currency",
                "category",
                "receipt_count",
                "subtotal_sum",
                "tax_sum",
                "discount_sum",
                "tip_sum",
                "total_amount_sum",
                "average_receipt_amount",
                "percentage_of_currency_total",
            ]
        )

        for r in rows:
            cnt = int(r.receipt_count)
            tot = quantize_money(r.total_sum)
            avg_amt = quantize_money(tot / Decimal(cnt)) if cnt > 0 else ZERO
            curr_tot = currency_totals.get(r.currency, ZERO)
            pct = quantize_money((tot / curr_tot) * HUNDRED) if curr_tot > ZERO else ZERO

            writer.writerow(
                [
                    sanitize_csv_text(r.currency),
                    sanitize_csv_text(r.category_name),
                    str(cnt),
                    format_decimal_str(r.subtotal_sum),
                    format_decimal_str(r.tax_sum),
                    format_decimal_str(r.discount_sum),
                    format_decimal_str(r.tip_sum),
                    format_decimal_str(tot),
                    format_decimal_str(avg_amt),
                    format_decimal_str(pct),
                ]
            )

        return output.getvalue()
