from fastapi import APIRouter, HTTPException, status
from sqlalchemy import create_engine, text
from app.core.config import settings
from app.schemas.health import HealthResponse

router = APIRouter(tags=["Health"])


def _probe_database() -> tuple[str, str]:
    """Probes PostgreSQL connectivity with a strict 1-second timeout."""
    db_status = "connected"
    overall_status = "healthy"
    try:
        sync_engine = create_engine(
            settings.SYNC_DATABASE_URI,
            connect_args={"connect_timeout": 1},
            pool_pre_ping=False,
        )
        try:
            with sync_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        finally:
            sync_engine.dispose()
    except Exception as exc:
        db_status = f"disconnected ({exc.__class__.__name__})"
        overall_status = "degraded"
    return overall_status, db_status


@router.get("/health", response_model=HealthResponse, status_code=status.HTTP_200_OK)
def check_health() -> HealthResponse:
    """Liveness and status health check verifying FastAPI server and PostgreSQL status."""
    overall_status, db_status = _probe_database()
    return HealthResponse(
        status=overall_status,
        service=settings.PROJECT_NAME,
        version=settings.VERSION,
        database=db_status,
        environment=settings.ENVIRONMENT,
    )


@router.get("/ready", response_model=HealthResponse, status_code=status.HTTP_200_OK)
def check_readiness() -> HealthResponse:
    """Readiness probe returning HTTP 200 when database is ready or HTTP 503 if unavailable."""
    overall_status, db_status = _probe_database()
    if overall_status != "healthy":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Service not ready: database is {db_status}",
        )
    return HealthResponse(
        status=overall_status,
        service=settings.PROJECT_NAME,
        version=settings.VERSION,
        database=db_status,
        environment=settings.ENVIRONMENT,
    )
