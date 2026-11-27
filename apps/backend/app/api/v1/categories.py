"""API router for expense categories."""

from typing import List
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.review import CategoryResponse
from app.services.categorization import CategorizationService

router = APIRouter(prefix="/categories", tags=["Categories"])


@router.get("", response_model=List[CategoryResponse], summary="List all expense categories")
async def list_categories(db: AsyncSession = Depends(get_db)) -> List[CategoryResponse]:
    """Retrieve all available system and user defined expense categories."""
    service = CategorizationService(db)
    categories = await service.list_categories()
    return [CategoryResponse.model_validate(c) for c in categories]
