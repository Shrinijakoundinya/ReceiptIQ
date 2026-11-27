"""Pydantic v2 schemas for Expense Analytics and Financial Reporting."""

from datetime import date, datetime
from decimal import Decimal
from typing import Dict, List, Literal, Optional
import uuid
from pydantic import BaseModel, ConfigDict, Field


class CurrencyOverviewMetrics(BaseModel):
    """Authoritative Decimal financial metrics for a single currency."""

    currency: str = Field(description="ISO 4217 3-letter currency code")
    total_approved_expenses: Decimal = Field(description="Sum of approved receipt totals in this currency")
    approved_receipt_count: int = Field(description="Count of approved receipts in this currency")
    average_approved_amount: Decimal = Field(description="Arithmetic mean of approved receipts in this currency")
    current_month_spending: Decimal = Field(description="Approved spending in current UTC calendar month")
    previous_month_spending: Decimal = Field(description="Approved spending in previous UTC calendar month")
    mom_change_amount: Decimal = Field(description="Month-over-month absolute spending difference")
    mom_change_percentage: Optional[Decimal] = Field(
        default=None,
        description="Month-over-month percentage change (null when previous month spending is 0.00)",
    )


class AnalyticsOverviewResponse(BaseModel):
    """High-level financial and operational overview scoped to the authenticated user."""

    primary_currency: str = Field(description="Selected or dominant currency for top-level metrics")
    available_currencies: List[str] = Field(description="All currencies present in user's receipts")
    total_approved_expenses: Decimal = Field(description="Total approved expenses in primary_currency")
    approved_receipt_count: int = Field(description="Approved receipts count in primary_currency")
    total_approved_count_all_currencies: int = Field(description="Total approved receipts across all currencies")
    average_approved_amount: Decimal = Field(description="Average approved receipt amount in primary_currency")
    pending_review_count: int = Field(description="Receipts awaiting review or in processing states")
    rejected_count: int = Field(description="Rejected receipts count")
    current_month_spending: Decimal = Field(description="Current-month approved spending in primary_currency")
    previous_month_spending: Decimal = Field(description="Previous-month approved spending in primary_currency")
    mom_change_amount: Decimal = Field(description="Current minus previous month spending in primary_currency")
    mom_change_percentage: Optional[Decimal] = Field(
        default=None,
        description="Month-over-month percentage change for primary_currency",
    )
    by_currency: List[CurrencyOverviewMetrics] = Field(
        default_factory=list,
        description="Per-currency breakdown ensuring different currencies are never mixed",
    )


class MonthlySpendingPoint(BaseModel):
    """Monthly aggregated spending for a single YYYY-MM period and currency."""

    month: str = Field(description="Calendar month in YYYY-MM format")
    label: str = Field(description="Human-readable month label, e.g. 'Nov 2026'")
    currency: str = Field(description="ISO currency code")
    total_amount: Decimal = Field(description="Total approved spending for the month")
    receipt_count: int = Field(description="Number of approved receipts in the month")


class MonthlySpendingResponse(BaseModel):
    """Monthly spending time series including zero-spend months."""

    currency: str
    start_month: str
    end_month: str
    total_in_range: Decimal
    items: List[MonthlySpendingPoint]
    by_currency: Dict[str, List[MonthlySpendingPoint]] = Field(default_factory=dict)


class CategoryBreakdownItem(BaseModel):
    """Approved spending and share percentage for an expense category."""

    category_name: str
    category_slug: str
    color: str
    currency: str
    total_amount: Decimal
    receipt_count: int
    percentage: Decimal = Field(description="Share of total currency spending (0.00 to 100.00)")


class CategoryBreakdownResponse(BaseModel):
    """Expense distribution by category for a specific currency (plus multi-currency map)."""

    currency: str
    total_spending: Decimal
    items: List[CategoryBreakdownItem]
    by_currency: Dict[str, List[CategoryBreakdownItem]] = Field(default_factory=dict)


class TopMerchantItem(BaseModel):
    """Aggregated approved spending for a merchant within a single currency."""

    merchant_name: str
    currency: str
    total_amount: Decimal
    receipt_count: int
    average_amount: Decimal
    percentage_of_currency_total: Decimal


class TopMerchantsResponse(BaseModel):
    """Ranked highest-spending merchants for the active currency."""

    currency: str
    limit: int
    items: List[TopMerchantItem]
    by_currency: Dict[str, List[TopMerchantItem]] = Field(default_factory=dict)


class RecentExpenseItem(BaseModel):
    """Summary of an individual approved expense record."""

    receipt_id: uuid.UUID
    merchant_name: str
    transaction_date: Optional[date] = None
    effective_date: date
    total_amount: Decimal
    currency: str
    category_name: str
    category_slug: str
    category_color: str
    is_corrected: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RecentExpensesResponse(BaseModel):
    """Paginated list of latest approved expenses."""

    total: int
    limit: int
    offset: int
    items: List[RecentExpenseItem]


class SpendingTrendPoint(BaseModel):
    """Date-bucketed spending data point (daily, weekly, or monthly)."""

    period: str = Field(description="Bucket identifier (YYYY-MM-DD or YYYY-MM)")
    period_start: date
    currency: str
    total_amount: Decimal
    receipt_count: int


class SpendingTrendsResponse(BaseModel):
    """Date-based spending trend series with configurable granularity."""

    currency: str
    granularity: Literal["daily", "weekly", "monthly"]
    start_date: date
    end_date: date
    total_in_period: Decimal
    items: List[SpendingTrendPoint]
