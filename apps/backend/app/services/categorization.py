"""Expense categorization service with deterministic keyword rules and database synchronization."""

from typing import List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.review import ExpenseCategory

# Deterministic merchant and keyword matching rules
CATEGORY_RULES: dict[str, list[str]] = {
    "groceries": [
        "mart", "supermarket", "grocery", "groceries", "market", "bazaar",
        "foods", "trader joe", "whole foods", "safeway", "kroger", "walmart",
        "costco", "aldi", "saathi", "bakery", "dairy", "provisions",
    ],
    "food-and-dining": [
        "restaurant", "cafe", "coffee", "bistro", "diner", "pizza", "burger",
        "starbucks", "mcdonald", "subway", "chipotle", "bar", "grill", "pub",
        "bakery", "kitchen", "eatery", "sushi", "taco", "steakhouse",
    ],
    "transportation": [
        "uber", "lyft", "taxi", "cab", "fuel", "gas", "petrol", "shell", "chevron",
        "exxon", "bp", "parking", "transit", "metro", "subway", "train", "airline",
        "toll", "car rental", "hertz", "enterprise",
    ],
    "healthcare": [
        "pharmacy", "chemist", "drug", "cvs", "walgreens", "hospital", "clinic",
        "medical", "doctor", "dental", "dentist", "optometry", "vision", "health",
        "medicine", "prescription", "lab",
    ],
    "shopping": [
        "amazon", "target", "ebay", "best buy", "apple store", "clothing", "apparel",
        "shoes", "boutique", "mall", "department store", "hardware", "home depot",
        "lowe", "furniture", "ikea",
    ],
    "utilities": [
        "electric", "power", "water", "gas co", "telecom", "verizon", "at&t",
        "t-mobile", "internet", "broadband", "comcast", "utility", "waste",
    ],
    "travel": [
        "hotel", "motel", "inn", "resort", "airbnb", "marriott", "hilton", "hyatt",
        "hostel", "flight", "boarding", "airline", "expedia", "booking.com",
    ],
    "education": [
        "school", "university", "college", "academy", "books", "bookstore",
        "training", "course", "udemy", "coursera", "tuition", "library",
    ],
    "entertainment": [
        "cinema", "theater", "theatre", "movie", "amc", "regal", "netflix",
        "spotify", "concert", "museum", "park", "game", "bowling", "ticket",
    ],
}


class CategorizationService:
    """Classifies receipts into standard expense categories."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def predict_category(
        self,
        merchant_name: Optional[str],
        line_items: List[dict] | None = None,
    ) -> Tuple[Optional[ExpenseCategory], float]:
        """Classifies a receipt by merchant and item keywords, returning (category, confidence)."""
        tokens: list[str] = []
        if merchant_name:
            tokens.extend(merchant_name.lower().split())

        if line_items:
            for item in line_items:
                desc = item.get("description", "")
                tokens.extend(desc.lower().split())

        joined_text = " ".join(tokens)

        best_slug = "other"
        best_score = 0.50

        # Scan rules
        for slug, keywords in CATEGORY_RULES.items():
            for kw in keywords:
                if kw in joined_text:
                    best_slug = slug
                    best_score = 0.85
                    break
            if best_score > 0.50:
                break

        # Query database for matching category
        stmt = select(ExpenseCategory).where(ExpenseCategory.slug == best_slug)
        res = await self.db.execute(stmt)
        cat = res.scalar_one_or_none()

        if not cat:
            # Fallback to any 'other'
            stmt = select(ExpenseCategory).where(ExpenseCategory.slug == "other")
            cat = (await self.db.execute(stmt)).scalar_one_or_none()

        return cat, best_score

    async def list_categories(self) -> List[ExpenseCategory]:
        """Lists all system and user defined categories."""
        stmt = select(ExpenseCategory).order_by(ExpenseCategory.name.asc())
        return list((await self.db.execute(stmt)).scalars().all())
