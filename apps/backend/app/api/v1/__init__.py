from fastapi import APIRouter
from app.api.v1.health import router as health_router
from app.api.v1.auth import router as auth_router
from app.api.v1.receipts import router as receipts_router
from app.api.v1.categories import router as categories_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.exports import router as exports_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(receipts_router)
api_v1_router.include_router(categories_router)
api_v1_router.include_router(analytics_router)
api_v1_router.include_router(exports_router)

__all__ = ["api_v1_router"]
