"""API router for expense categories."""

from typing import List
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.review import CategoryResponse
from app.services.categorization import CategorizationService

router = APIRouter(prefix="/categories", tags=["Categories"])


@router.get("", response_model=List[CategoryResponse], summary="List all expense categories")
async def list_categories(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[CategoryResponse]:
    """Retrieve all available system and user defined expense categories."""
    service = CategorizationService(db)
    categories = await service.list_categories()
    return [CategoryResponse.model_validate(c) for c in categories]
