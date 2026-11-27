"""Authenticated REST API router for Expense Analytics and Financial Reporting."""

from datetime import date
from typing import Literal, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.analytics import (
    AnalyticsOverviewResponse,
    CategoryBreakdownResponse,
    MonthlySpendingResponse,
    RecentExpensesResponse,
    SpendingTrendsResponse,
    TopMerchantsResponse,
)
from app.services.analytics import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get(
    "/overview",
    response_model=AnalyticsOverviewResponse,
    summary="Get financial and operational overview metrics",
)
async def get_analytics_overview(
    start_date: Optional[date] = Query(None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="Inclusive end date (YYYY-MM-DD)"),
    category: Optional[str] = Query(None, description="Filter by category slug or name"),
    currency: Optional[str] = Query(None, description="Filter or select primary ISO currency code"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AnalyticsOverviewResponse:
    """Returns Decimal-accurate overview metrics scoped strictly to the authenticated user."""
    service = AnalyticsService(db)
    return await service.get_overview(
        user_id=current_user.id,
        start_date=start_date,
        end_date=end_date,
        category=category,
        currency=currency,
    )


@router.get(
    "/monthly-spending",
    response_model=MonthlySpendingResponse,
    summary="Get monthly approved spending totals including zero-spending months",
)
async def get_monthly_spending(
    start_date: Optional[date] = Query(None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="Inclusive end date (YYYY-MM-DD)"),
    months: int = Query(6, ge=1, le=36, description="Lookback months when start_date is omitted"),
    category: Optional[str] = Query(None, description="Filter by category slug or name"),
    currency: Optional[str] = Query(None, description="ISO currency code"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MonthlySpendingResponse:
    """Returns contiguous monthly spending totals for the authenticated user."""
    service = AnalyticsService(db)
    return await service.get_monthly_spending(
        user_id=current_user.id,
        start_date=start_date,
        end_date=end_date,
        months=months,
        category=category,
        currency=currency,
    )


@router.get(
    "/category-breakdown",
    response_model=CategoryBreakdownResponse,
    summary="Get approved spending distribution by expense category",
)
async def get_category_breakdown(
    start_date: Optional[date] = Query(None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="Inclusive end date (YYYY-MM-DD)"),
    category: Optional[str] = Query(None, description="Filter by category slug or name"),
    currency: Optional[str] = Query(None, description="ISO currency code"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CategoryBreakdownResponse:
    """Returns category spending totals and percentage shares per currency."""
    service = AnalyticsService(db)
    return await service.get_category_breakdown(
        user_id=current_user.id,
        start_date=start_date,
        end_date=end_date,
        category=category,
        currency=currency,
    )


@router.get(
    "/top-merchants",
    response_model=TopMerchantsResponse,
    summary="Get highest-spending merchants with total amount and receipt count",
)
async def get_top_merchants(
    limit: int = Query(10, ge=1, le=50, description="Maximum merchants to return"),
    start_date: Optional[date] = Query(None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="Inclusive end date (YYYY-MM-DD)"),
    category: Optional[str] = Query(None, description="Filter by category slug or name"),
    currency: Optional[str] = Query(None, description="ISO currency code"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TopMerchantsResponse:
    """Returns highest-spending merchants for the authenticated user."""
    service = AnalyticsService(db)
    return await service.get_top_merchants(
        user_id=current_user.id,
        limit=limit,
        start_date=start_date,
        end_date=end_date,
        category=category,
        currency=currency,
    )


@router.get(
    "/recent-expenses",
    response_model=RecentExpensesResponse,
    summary="Get paginated recent approved expenses",
)
async def get_recent_expenses(
    limit: int = Query(10, ge=1, le=100, description="Page size"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    start_date: Optional[date] = Query(None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="Inclusive end date (YYYY-MM-DD)"),
    category: Optional[str] = Query(None, description="Filter by category slug or name"),
    currency: Optional[str] = Query(None, description="ISO currency code"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RecentExpensesResponse:
    """Returns latest approved expenses for the authenticated user."""
    service = AnalyticsService(db)
    return await service.get_recent_expenses(
        user_id=current_user.id,
        limit=limit,
        offset=offset,
        start_date=start_date,
        end_date=end_date,
        category=category,
        currency=currency,
    )


@router.get(
    "/spending-trends",
    response_model=SpendingTrendsResponse,
    summary="Get date-bucketed spending trend series (daily, weekly, or monthly)",
)
async def get_spending_trends(
    granularity: Literal["daily", "weekly", "monthly"] = Query(
        "daily", description="Aggregation bucket granularity"
    ),
    start_date: Optional[date] = Query(None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="Inclusive end date (YYYY-MM-DD)"),
    category: Optional[str] = Query(None, description="Filter by category slug or name"),
    currency: Optional[str] = Query(None, description="ISO currency code"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpendingTrendsResponse:
    """Returns date-based spending trend series for the authenticated user."""
    service = AnalyticsService(db)
    return await service.get_spending_trends(
        user_id=current_user.id,
        granularity=granularity,
        start_date=start_date,
        end_date=end_date,
        category=category,
        currency=currency,
    )
