"""Database-driven expense analytics service with strict Decimal precision and multi-currency isolation."""

import calendar
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Literal, Optional, Tuple
import uuid
from sqlalchemy import Date, Numeric, and_, case, cast, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.receipt import ProcessingStatus, Receipt
from app.models.review import ExpenseCategory, ReceiptCorrection
from app.schemas.analytics import (
    AnalyticsOverviewResponse,
    CategoryBreakdownItem,
    CategoryBreakdownResponse,
    CurrencyOverviewMetrics,
    MonthlySpendingPoint,
    MonthlySpendingResponse,
    RecentExpenseItem,
    RecentExpensesResponse,
    SpendingTrendPoint,
    SpendingTrendsResponse,
    TopMerchantItem,
    TopMerchantsResponse,
)

ZERO = Decimal("0.00")
HUNDRED = Decimal("100.00")
CENT = Decimal("0.01")

PENDING_STATUSES = (
    ProcessingStatus.UPLOADED,
    ProcessingStatus.QUEUED,
    ProcessingStatus.PROCESSING,
    ProcessingStatus.NEEDS_REVIEW,
    ProcessingStatus.COMPLETED,
)


def quantize_money(value: Optional[Decimal | int | float | str]) -> Decimal:
    """Quantizes a monetary value strictly to 2 decimal places using ROUND_HALF_UP."""
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        return value.quantize(CENT, rounding=ROUND_HALF_UP)
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def add_months(sourcedate: date, months: int) -> date:
    """Returns the first day of the calendar month shifted by `months`."""
    month = sourcedate.month - 1 + months
    year = sourcedate.year + month // 12
    month = month % 12 + 1
    return date(year, month, 1)


def last_day_of_month(d: date) -> date:
    """Returns the last calendar date of the month for date `d`."""
    _, last_day = calendar.monthrange(d.year, d.month)
    return date(d.year, d.month, last_day)


class AnalyticsService:
    """Executes SQL-level financial aggregations scoped strictly to the authenticated tenant."""

    def __init__(self, db: AsyncSession):
        self.db = db

    def _latest_correction_cte(self):
        """Constructs a PostgreSQL DISTINCT ON CTE returning at most one latest correction per receipt."""
        return (
            select(
                ReceiptCorrection.receipt_id,
                ReceiptCorrection.version,
                ReceiptCorrection.merchant_name,
                ReceiptCorrection.merchant_address,
                ReceiptCorrection.transaction_date,
                ReceiptCorrection.currency,
                ReceiptCorrection.receipt_number,
                ReceiptCorrection.payment_method,
                ReceiptCorrection.subtotal,
                ReceiptCorrection.tax,
                ReceiptCorrection.discount,
                ReceiptCorrection.tip,
                ReceiptCorrection.total,
                ReceiptCorrection.line_items_data,
            )
            .distinct(ReceiptCorrection.receipt_id)
            .order_by(ReceiptCorrection.receipt_id, ReceiptCorrection.version.desc())
            .cte("latest_corrections")
        )

    def _effective_columns(self, lc_cte):
        """Returns authoritative SQL expressions prioritizing human corrections over extracted values."""
        eff_total = cast(
            func.coalesce(lc_cte.c.total, Receipt.total_amount, ZERO),
            Numeric(12, 2),
        )
        eff_currency = func.upper(
            func.coalesce(
                func.nullif(func.trim(lc_cte.c.currency), ""),
                func.nullif(func.trim(Receipt.currency), ""),
                "USD",
            )
        )
        eff_merchant = func.coalesce(
            func.nullif(func.trim(lc_cte.c.merchant_name), ""),
            func.nullif(func.trim(Receipt.merchant_name), ""),
            "Unknown Merchant",
        )
        eff_date = func.coalesce(
            lc_cte.c.transaction_date,
            Receipt.transaction_date,
            cast(Receipt.created_at, Date),
        )
        eff_cat_name = func.coalesce(
            ExpenseCategory.name,
            func.nullif(func.trim(Receipt.category), ""),
            "Uncategorized",
        )
        eff_cat_slug = func.coalesce(
            ExpenseCategory.slug,
            func.lower(func.nullif(func.trim(Receipt.category), "")),
            "uncategorized",
        )
        eff_cat_color = func.coalesce(
            ExpenseCategory.color,
            "#94A3B8",
        )
        return {
            "total": eff_total,
            "currency": eff_currency,
            "merchant": eff_merchant,
            "date": eff_date,
            "cat_name": eff_cat_name,
            "cat_slug": eff_cat_slug,
            "cat_color": eff_cat_color,
        }

    def _apply_common_filters(
        self,
        stmt,
        user_id: uuid.UUID,
        cols: dict,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        category: Optional[str] = None,
        currency: Optional[str] = None,
        only_approved: bool = True,
    ):
        """Applies tenant scoping and optional date, category, currency, and approval filters."""
        stmt = stmt.where(Receipt.user_id == user_id)
        if only_approved:
            stmt = stmt.where(Receipt.status == ProcessingStatus.APPROVED)
        if start_date:
            stmt = stmt.where(cols["date"] >= start_date)
        if end_date:
            stmt = stmt.where(cols["date"] <= end_date)
        if currency and currency.strip():
            stmt = stmt.where(cols["currency"] == currency.strip().upper())
        if category and category.strip() and category.strip().lower() != "all":
            cat_clean = category.strip().lower()
            if cat_clean == "uncategorized":
                stmt = stmt.where(
                    and_(
                        Receipt.category_id.is_(None),
                        or_(Receipt.category.is_(None), func.trim(Receipt.category) == ""),
                    )
                )
            else:
                stmt = stmt.where(
                    or_(
                        func.lower(cols["cat_slug"]) == cat_clean,
                        func.lower(cols["cat_name"]) == cat_clean,
                    )
                )
        return stmt

    async def _resolve_currencies(
        self,
        user_id: uuid.UUID,
        requested_currency: Optional[str] = None,
    ) -> Tuple[str, List[str]]:
        """Determines all currencies used by the tenant and resolves the primary currency."""
        lc_cte = self._latest_correction_cte()
        cols = self._effective_columns(lc_cte)

        stmt = (
            select(
                cols["currency"].label("currency"),
                func.count(Receipt.id).label("cnt"),
                func.sum(
                    case((Receipt.status == ProcessingStatus.APPROVED, 1), else_=0)
                ).label("approved_cnt"),
            )
            .select_from(Receipt)
            .outerjoin(lc_cte, lc_cte.c.receipt_id == Receipt.id)
            .where(Receipt.user_id == user_id)
            .group_by(cols["currency"])
            .order_by(
                desc(func.sum(case((Receipt.status == ProcessingStatus.APPROVED, 1), else_=0))),
                desc(func.count(Receipt.id)),
                cols["currency"].asc(),
            )
        )
        rows = (await self.db.execute(stmt)).all()
        available = [r.currency for r in rows if r.currency]

        if requested_currency and requested_currency.strip():
            req = requested_currency.strip().upper()
            if req not in available:
                available = [req] + available
            return req, available

        if available:
            return available[0], available
        return "USD", ["USD"]

    async def get_overview(
        self,
        user_id: uuid.UUID,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        category: Optional[str] = None,
        currency: Optional[str] = None,
        reference_date: Optional[date] = None,
    ) -> AnalyticsOverviewResponse:
        """Computes SQL-aggregated overview metrics with strict per-currency isolation."""
        ref_date = reference_date or end_date or datetime.now(timezone.utc).date()
        curr_month_start = ref_date.replace(day=1)
        curr_month_end = last_day_of_month(curr_month_start)
        prev_month_end = curr_month_start - timedelta(days=1)
        prev_month_start = prev_month_end.replace(day=1)

        primary_currency, available_currencies = await self._resolve_currencies(user_id, currency)

        lc_cte = self._latest_correction_cte()
        cols = self._effective_columns(lc_cte)

        # 1. Operational status counts (Approved, Pending Review, Rejected) within filter scope
        status_stmt = (
            select(
                Receipt.status,
                func.count(Receipt.id).label("cnt"),
            )
            .select_from(Receipt)
            .outerjoin(lc_cte, lc_cte.c.receipt_id == Receipt.id)
            .outerjoin(ExpenseCategory, ExpenseCategory.id == Receipt.category_id)
        )
        status_stmt = self._apply_common_filters(
            status_stmt,
            user_id=user_id,
            cols=cols,
            start_date=start_date,
            end_date=end_date,
            category=category,
            currency=currency,
            only_approved=False,
        ).group_by(Receipt.status)

        status_rows = (await self.db.execute(status_stmt)).all()
        total_approved_all = 0
        pending_review_count = 0
        rejected_count = 0

        for row in status_rows:
            if row.status == ProcessingStatus.APPROVED:
                total_approved_all += int(row.cnt)
            elif row.status == ProcessingStatus.REJECTED:
                rejected_count += int(row.cnt)
            elif row.status in PENDING_STATUSES:
                pending_review_count += int(row.cnt)

        # 2. Per-currency financial aggregations for APPROVED receipts in filter scope
        fin_stmt = (
            select(
                cols["currency"].label("currency"),
                func.count(Receipt.id).label("approved_count"),
                func.coalesce(func.sum(cols["total"]), ZERO).label("total_sum"),
            )
            .select_from(Receipt)
            .outerjoin(lc_cte, lc_cte.c.receipt_id == Receipt.id)
            .outerjoin(ExpenseCategory, ExpenseCategory.id == Receipt.category_id)
        )
        fin_stmt = self._apply_common_filters(
            fin_stmt,
            user_id=user_id,
            cols=cols,
            start_date=start_date,
            end_date=end_date,
            category=category,
            currency=currency,
            only_approved=True,
        ).group_by(cols["currency"]).order_by(cols["currency"].asc())

        fin_rows = {r.currency: r for r in (await self.db.execute(fin_stmt)).all()}

        # 3. Current-month and Previous-month approved spending per currency
        mom_stmt = (
            select(
                cols["currency"].label("currency"),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    cols["date"] >= curr_month_start,
                                    cols["date"] <= curr_month_end,
                                ),
                                cols["total"],
                            ),
                            else_=ZERO,
                        )
                    ),
                    ZERO,
                ).label("curr_month_sum"),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    cols["date"] >= prev_month_start,
                                    cols["date"] <= prev_month_end,
                                ),
                                cols["total"],
                            ),
                            else_=ZERO,
                        )
                    ),
                    ZERO,
                ).label("prev_month_sum"),
            )
            .select_from(Receipt)
            .outerjoin(lc_cte, lc_cte.c.receipt_id == Receipt.id)
            .outerjoin(ExpenseCategory, ExpenseCategory.id == Receipt.category_id)
        )
        mom_stmt = self._apply_common_filters(
            mom_stmt,
            user_id=user_id,
            cols=cols,
            start_date=None,
            end_date=None,
            category=category,
            currency=currency,
            only_approved=True,
        ).group_by(cols["currency"])

        mom_rows = {r.currency: r for r in (await self.db.execute(mom_stmt)).all()}

        all_curr_keys = sorted(set(fin_rows.keys()) | set(mom_rows.keys()) | {primary_currency})
        by_currency_list: List[CurrencyOverviewMetrics] = []
        primary_metrics: Optional[CurrencyOverviewMetrics] = None

        for curr_code in all_curr_keys:
            f_row = fin_rows.get(curr_code)
            m_row = mom_rows.get(curr_code)

            app_count = int(f_row.approved_count) if f_row else 0
            total_exp = quantize_money(f_row.total_sum if f_row else ZERO)
            avg_exp = (
                quantize_money(total_exp / Decimal(app_count))
                if app_count > 0
                else ZERO
            )
            curr_m = quantize_money(m_row.curr_month_sum if m_row else ZERO)
            prev_m = quantize_money(m_row.prev_month_sum if m_row else ZERO)
            mom_diff = quantize_money(curr_m - prev_m)
            mom_pct = (
                quantize_money(((curr_m - prev_m) / prev_m) * HUNDRED)
                if prev_m > ZERO
                else None
            )

            metrics = CurrencyOverviewMetrics(
                currency=curr_code,
                total_approved_expenses=total_exp,
                approved_receipt_count=app_count,
                average_approved_amount=avg_exp,
                current_month_spending=curr_m,
                previous_month_spending=prev_m,
                mom_change_amount=mom_diff,
                mom_change_percentage=mom_pct,
            )
            if app_count > 0 or curr_code == primary_currency:
                by_currency_list.append(metrics)
            if curr_code == primary_currency:
                primary_metrics = metrics

        if primary_metrics is None:
            primary_metrics = CurrencyOverviewMetrics(
                currency=primary_currency,
                total_approved_expenses=ZERO,
                approved_receipt_count=0,
                average_approved_amount=ZERO,
                current_month_spending=ZERO,
                previous_month_spending=ZERO,
                mom_change_amount=ZERO,
                mom_change_percentage=None,
            )

        return AnalyticsOverviewResponse(
            primary_currency=primary_currency,
            available_currencies=available_currencies,
            total_approved_expenses=primary_metrics.total_approved_expenses,
            approved_receipt_count=primary_metrics.approved_receipt_count,
            total_approved_count_all_currencies=total_approved_all,
            average_approved_amount=primary_metrics.average_approved_amount,
            pending_review_count=pending_review_count,
            rejected_count=rejected_count,
            current_month_spending=primary_metrics.current_month_spending,
            previous_month_spending=primary_metrics.previous_month_spending,
            mom_change_amount=primary_metrics.mom_change_amount,
            mom_change_percentage=primary_metrics.mom_change_percentage,
            by_currency=by_currency_list,
        )

    async def get_monthly_spending(
        self,
        user_id: uuid.UUID,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        months: int = 6,
        category: Optional[str] = None,
        currency: Optional[str] = None,
    ) -> MonthlySpendingResponse:
        """Aggregates monthly approved spending and populates zero-spending months."""
        primary_currency, available_currencies = await self._resolve_currencies(user_id, currency)

        effective_end = end_date or datetime.now(timezone.utc).date()
        end_month_first = effective_end.replace(day=1)
        if start_date:
            start_month_first = start_date.replace(day=1)
        else:
            start_month_first = add_months(end_month_first, -(months - 1))

        if start_month_first > end_month_first:
            start_month_first, end_month_first = end_month_first, start_month_first

        range_start = start_date or start_month_first
        range_end = end_date or last_day_of_month(end_month_first)

        # Generate contiguous YYYY-MM list
        month_keys: List[Tuple[str, str]] = []
        cursor = start_month_first
        while cursor <= end_month_first:
            ym = f"{cursor.year:04d}-{cursor.month:02d}"
            label = cursor.strftime("%b %Y")
            month_keys.append((ym, label))
            cursor = add_months(cursor, 1)

        lc_cte = self._latest_correction_cte()
        cols = self._effective_columns(lc_cte)
        ym_expr = func.to_char(cols["date"], "YYYY-MM")

        stmt = (
            select(
                cols["currency"].label("currency"),
                ym_expr.label("ym"),
                func.coalesce(func.sum(cols["total"]), ZERO).label("total_sum"),
                func.count(Receipt.id).label("cnt"),
            )
            .select_from(Receipt)
            .outerjoin(lc_cte, lc_cte.c.receipt_id == Receipt.id)
            .outerjoin(ExpenseCategory, ExpenseCategory.id == Receipt.category_id)
        )
        stmt = self._apply_common_filters(
            stmt,
            user_id=user_id,
            cols=cols,
            start_date=range_start,
            end_date=range_end,
            category=category,
            currency=currency,
            only_approved=True,
        ).group_by(cols["currency"], ym_expr).order_by(cols["currency"].asc(), ym_expr.asc())

        rows = (await self.db.execute(stmt)).all()

        # Map (currency, ym) -> (total_sum, cnt)
        agg_map: Dict[Tuple[str, str], Tuple[Decimal, int]] = {}
        currencies_seen = set(available_currencies) | {primary_currency}
        for r in rows:
            currencies_seen.add(r.currency)
            agg_map[(r.currency, r.ym)] = (quantize_money(r.total_sum), int(r.cnt))

        by_currency: Dict[str, List[MonthlySpendingPoint]] = {}
        for curr_code in sorted(currencies_seen):
            points: List[MonthlySpendingPoint] = []
            for ym, label in month_keys:
                tot, cnt = agg_map.get((curr_code, ym), (ZERO, 0))
                points.append(
                    MonthlySpendingPoint(
                        month=ym,
                        label=label,
                        currency=curr_code,
                        total_amount=tot,
                        receipt_count=cnt,
                    )
                )
            by_currency[curr_code] = points

        primary_items = by_currency.get(primary_currency, [])
        total_in_range = quantize_money(sum((p.total_amount for p in primary_items), ZERO))

        return MonthlySpendingResponse(
            currency=primary_currency,
            start_month=month_keys[0][0] if month_keys else "",
            end_month=month_keys[-1][0] if month_keys else "",
            total_in_range=total_in_range,
            items=primary_items,
            by_currency=by_currency,
        )

    async def get_category_breakdown(
        self,
        user_id: uuid.UUID,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        category: Optional[str] = None,
        currency: Optional[str] = None,
    ) -> CategoryBreakdownResponse:
        """Computes category spending breakdown and Decimal percentage share per currency."""
        primary_currency, _ = await self._resolve_currencies(user_id, currency)

        lc_cte = self._latest_correction_cte()
        cols = self._effective_columns(lc_cte)

        stmt = (
            select(
                cols["currency"].label("currency"),
                cols["cat_name"].label("cat_name"),
                cols["cat_slug"].label("cat_slug"),
                cols["cat_color"].label("cat_color"),
                func.coalesce(func.sum(cols["total"]), ZERO).label("total_sum"),
                func.count(Receipt.id).label("cnt"),
            )
            .select_from(Receipt)
            .outerjoin(lc_cte, lc_cte.c.receipt_id == Receipt.id)
            .outerjoin(ExpenseCategory, ExpenseCategory.id == Receipt.category_id)
        )
        stmt = self._apply_common_filters(
            stmt,
            user_id=user_id,
            cols=cols,
            start_date=start_date,
            end_date=end_date,
            category=category,
            currency=currency,
            only_approved=True,
        ).group_by(
            cols["currency"],
            cols["cat_name"],
            cols["cat_slug"],
            cols["cat_color"],
        ).order_by(
            cols["currency"].asc(),
            desc(func.sum(cols["total"])),
            cols["cat_name"].asc(),
        )

        rows = (await self.db.execute(stmt)).all()

        # Group by currency first to compute accurate currency-specific percentages
        grouped_rows: Dict[str, list] = {}
        for r in rows:
            grouped_rows.setdefault(r.currency, []).append(r)

        by_currency: Dict[str, List[CategoryBreakdownItem]] = {}
        for curr_code, curr_rows in grouped_rows.items():
            curr_total = sum((quantize_money(r.total_sum) for r in curr_rows), ZERO)
            items: List[CategoryBreakdownItem] = []
            for r in curr_rows:
                amt = quantize_money(r.total_sum)
                pct = (
                    quantize_money((amt / curr_total) * HUNDRED)
                    if curr_total > ZERO
                    else ZERO
                )
                items.append(
                    CategoryBreakdownItem(
                        category_name=r.cat_name,
                        category_slug=r.cat_slug,
                        color=r.cat_color,
                        currency=curr_code,
                        total_amount=amt,
                        receipt_count=int(r.cnt),
                        percentage=pct,
                    )
                )
            by_currency[curr_code] = items

        primary_items = by_currency.get(primary_currency, [])
        primary_total = quantize_money(sum((i.total_amount for i in primary_items), ZERO))

        return CategoryBreakdownResponse(
            currency=primary_currency,
            total_spending=primary_total,
            items=primary_items,
            by_currency=by_currency,
        )

    async def get_top_merchants(
        self,
        user_id: uuid.UUID,
        limit: int = 10,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        category: Optional[str] = None,
        currency: Optional[str] = None,
    ) -> TopMerchantsResponse:
        """Computes top merchants ranked by approved spending per currency."""
        primary_currency, _ = await self._resolve_currencies(user_id, currency)

        lc_cte = self._latest_correction_cte()
        cols = self._effective_columns(lc_cte)

        stmt = (
            select(
                cols["currency"].label("currency"),
                cols["merchant"].label("merchant_name"),
                func.coalesce(func.sum(cols["total"]), ZERO).label("total_sum"),
                func.count(Receipt.id).label("cnt"),
            )
            .select_from(Receipt)
            .outerjoin(lc_cte, lc_cte.c.receipt_id == Receipt.id)
            .outerjoin(ExpenseCategory, ExpenseCategory.id == Receipt.category_id)
        )
        stmt = self._apply_common_filters(
            stmt,
            user_id=user_id,
            cols=cols,
            start_date=start_date,
            end_date=end_date,
            category=category,
            currency=currency,
            only_approved=True,
        ).group_by(
            cols["currency"],
            cols["merchant"],
        ).order_by(
            cols["currency"].asc(),
            desc(func.sum(cols["total"])),
            desc(func.count(Receipt.id)),
            cols["merchant"].asc(),
        )

        rows = (await self.db.execute(stmt)).all()

        grouped: Dict[str, list] = {}
        for r in rows:
            grouped.setdefault(r.currency, []).append(r)

        by_currency: Dict[str, List[TopMerchantItem]] = {}
        for curr_code, curr_rows in grouped.items():
            curr_total = sum((quantize_money(r.total_sum) for r in curr_rows), ZERO)
            items: List[TopMerchantItem] = []
            for r in curr_rows[:limit]:
                amt = quantize_money(r.total_sum)
                cnt = int(r.cnt)
                avg_amt = quantize_money(amt / Decimal(cnt)) if cnt > 0 else ZERO
                pct = quantize_money((amt / curr_total) * HUNDRED) if curr_total > ZERO else ZERO
                items.append(
                    TopMerchantItem(
                        merchant_name=r.merchant_name,
                        currency=curr_code,
                        total_amount=amt,
                        receipt_count=cnt,
                        average_amount=avg_amt,
                        percentage_of_currency_total=pct,
                    )
                )
            by_currency[curr_code] = items

        return TopMerchantsResponse(
            currency=primary_currency,
            limit=limit,
            items=by_currency.get(primary_currency, []),
            by_currency=by_currency,
        )

    async def get_recent_expenses(
        self,
        user_id: uuid.UUID,
        limit: int = 10,
        offset: int = 0,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        category: Optional[str] = None,
        currency: Optional[str] = None,
    ) -> RecentExpensesResponse:
        """Retrieves paginated recent approved expenses with effective correction values."""
        lc_cte = self._latest_correction_cte()
        cols = self._effective_columns(lc_cte)

        count_stmt = (
            select(func.count(Receipt.id))
            .select_from(Receipt)
            .outerjoin(lc_cte, lc_cte.c.receipt_id == Receipt.id)
            .outerjoin(ExpenseCategory, ExpenseCategory.id == Receipt.category_id)
        )
        count_stmt = self._apply_common_filters(
            count_stmt,
            user_id=user_id,
            cols=cols,
            start_date=start_date,
            end_date=end_date,
            category=category,
            currency=currency,
            only_approved=True,
        )
        total = int((await self.db.execute(count_stmt)).scalar_one())

        stmt = (
            select(
                Receipt.id.label("receipt_id"),
                cols["merchant"].label("merchant_name"),
                func.coalesce(lc_cte.c.transaction_date, Receipt.transaction_date).label("tx_date"),
                cols["date"].label("eff_date"),
                cols["total"].label("total_amount"),
                cols["currency"].label("currency"),
                cols["cat_name"].label("cat_name"),
                cols["cat_slug"].label("cat_slug"),
                cols["cat_color"].label("cat_color"),
                lc_cte.c.version.label("corr_version"),
                Receipt.created_at.label("created_at"),
            )
            .select_from(Receipt)
            .outerjoin(lc_cte, lc_cte.c.receipt_id == Receipt.id)
            .outerjoin(ExpenseCategory, ExpenseCategory.id == Receipt.category_id)
        )
        stmt = self._apply_common_filters(
            stmt,
            user_id=user_id,
            cols=cols,
            start_date=start_date,
            end_date=end_date,
            category=category,
            currency=currency,
            only_approved=True,
        ).order_by(cols["date"].desc(), Receipt.created_at.desc()).limit(limit).offset(offset)

        rows = (await self.db.execute(stmt)).all()
        items = [
            RecentExpenseItem(
                receipt_id=r.receipt_id,
                merchant_name=r.merchant_name,
                transaction_date=r.tx_date,
                effective_date=r.eff_date,
                total_amount=quantize_money(r.total_amount),
                currency=r.currency,
                category_name=r.cat_name,
                category_slug=r.cat_slug,
                category_color=r.cat_color,
                is_corrected=r.corr_version is not None,
                created_at=r.created_at,
            )
            for r in rows
        ]

        return RecentExpensesResponse(
            total=total,
            limit=limit,
            offset=offset,
            items=items,
        )

    async def get_spending_trends(
        self,
        user_id: uuid.UUID,
        granularity: Literal["daily", "weekly", "monthly"] = "daily",
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        category: Optional[str] = None,
        currency: Optional[str] = None,
    ) -> SpendingTrendsResponse:
        """Computes date-bucketed spending series (daily, weekly, or monthly)."""
        primary_currency, _ = await self._resolve_currencies(user_id, currency)

        eff_end = end_date or datetime.now(timezone.utc).date()
        if start_date:
            eff_start = start_date
        else:
            if granularity == "daily":
                eff_start = eff_end - timedelta(days=29)
            elif granularity == "weekly":
                eff_start = eff_end - timedelta(weeks=11)
            else:
                eff_start = add_months(eff_end.replace(day=1), -5)

        if eff_start > eff_end:
            eff_start, eff_end = eff_end, eff_start

        lc_cte = self._latest_correction_cte()
        cols = self._effective_columns(lc_cte)

        if granularity == "daily":
            bucket_date_expr = cols["date"]
        elif granularity == "weekly":
            bucket_date_expr = cast(func.date_trunc("week", cols["date"]), Date)
        else:
            bucket_date_expr = cast(func.date_trunc("month", cols["date"]), Date)

        stmt = (
            select(
                bucket_date_expr.label("bucket_start"),
                func.coalesce(func.sum(cols["total"]), ZERO).label("total_sum"),
                func.count(Receipt.id).label("cnt"),
            )
            .select_from(Receipt)
            .outerjoin(lc_cte, lc_cte.c.receipt_id == Receipt.id)
            .outerjoin(ExpenseCategory, ExpenseCategory.id == Receipt.category_id)
        )
        stmt = self._apply_common_filters(
            stmt,
            user_id=user_id,
            cols=cols,
            start_date=eff_start,
            end_date=eff_end,
            category=category,
            currency=primary_currency,
            only_approved=True,
        ).group_by(bucket_date_expr).order_by(bucket_date_expr.asc())

        rows = (await self.db.execute(stmt)).all()
        bucket_map: Dict[date, Tuple[Decimal, int]] = {
            r.bucket_start: (quantize_money(r.total_sum), int(r.cnt))
            for r in rows
            if r.bucket_start is not None
        }

        items: List[SpendingTrendPoint] = []
        if granularity == "daily":
            cursor = eff_start
            while cursor <= eff_end:
                tot, cnt = bucket_map.get(cursor, (ZERO, 0))
                items.append(
                    SpendingTrendPoint(
                        period=cursor.isoformat(),
                        period_start=cursor,
                        currency=primary_currency,
                        total_amount=tot,
                        receipt_count=cnt,
                    )
                )
                cursor += timedelta(days=1)
        elif granularity == "weekly":
            cursor = eff_start - timedelta(days=eff_start.weekday())
            end_week = eff_end - timedelta(days=eff_end.weekday())
            while cursor <= end_week:
                tot, cnt = bucket_map.get(cursor, (ZERO, 0))
                items.append(
                    SpendingTrendPoint(
                        period=cursor.isoformat(),
                        period_start=cursor,
                        currency=primary_currency,
                        total_amount=tot,
                        receipt_count=cnt,
                    )
                )
                cursor += timedelta(weeks=1)
        else:
            cursor = eff_start.replace(day=1)
            end_month = eff_end.replace(day=1)
            while cursor <= end_month:
                tot, cnt = bucket_map.get(cursor, (ZERO, 0))
                items.append(
                    SpendingTrendPoint(
                        period=f"{cursor.year:04d}-{cursor.month:02d}",
                        period_start=cursor,
                        currency=primary_currency,
                        total_amount=tot,
                        receipt_count=cnt,
                    )
                )
                cursor = add_months(cursor, 1)

        total_in_period = quantize_money(sum((i.total_amount for i in items), ZERO))

        return SpendingTrendsResponse(
            currency=primary_currency,
            granularity=granularity,
            start_date=eff_start,
            end_date=eff_end,
            total_in_period=total_in_period,
            items=items,
        )
