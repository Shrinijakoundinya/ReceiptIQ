from fastapi import APIRouter, status
from sqlalchemy import create_engine, text
from app.core.config import settings
from app.schemas.health import HealthResponse

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse, status_code=status.HTTP_200_OK)
def check_health() -> HealthResponse:
    """Comprehensive health check verifying FastAPI server and PostgreSQL readiness."""
    db_status = "connected"
    overall_status = "healthy"

    try:
        # Use sync engine with 1-second connect_timeout so health check returns immediately
        sync_engine = create_engine(
            settings.SYNC_DATABASE_URI,
            connect_args={"connect_timeout": 1},
            pool_pre_ping=False,
        )
        with sync_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:
        db_status = f"disconnected ({exc.__class__.__name__})"
        overall_status = "degraded"

    return HealthResponse(
        status=overall_status,
        service=settings.PROJECT_NAME,
        version=settings.VERSION,
        database=db_status,
        environment=settings.ENVIRONMENT,
    )
