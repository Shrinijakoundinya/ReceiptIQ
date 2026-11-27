from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.v1 import api_v1_router
from app.core.config import settings
from app.core.database import async_engine
from app.core.exceptions import ReceiptIQException


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manages application startup and graceful shutdown of async database connections."""
    yield
    await async_engine.dispose()


is_prod = settings.ENVIRONMENT.strip().lower() == "production" and not settings.DEBUG

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="ReceiptIQ - AI-powered receipt intelligence and financial analytics platform.",
    openapi_url=None if is_prod else f"{settings.API_V1_STR}/openapi.json",
    docs_url=None if is_prod else f"{settings.API_V1_STR}/docs",
    redoc_url=None if is_prod else f"{settings.API_V1_STR}/redoc",
    lifespan=lifespan,
)


class SecurityHardeningMiddleware(BaseHTTPMiddleware):
    """Applies defensive HTTP security headers and enforces request payload size limits."""

    async def dispatch(self, request: Request, call_next):
        # Enforce outer request body size envelope (MAX_UPLOAD_SIZE_BYTES + 1 MB multipart overhead)
        content_length = request.headers.get("content-length")
        max_envelope = settings.MAX_UPLOAD_SIZE_BYTES + (1024 * 1024)
        if content_length:
            try:
                if int(content_length) > max_envelope:
                    return JSONResponse(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        content={"detail": "Request payload exceeds maximum allowed size."},
                    )
            except ValueError:
                pass

        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["X-XSS-Protection"] = "0"
        if "Cache-Control" not in response.headers:
            response.headers["Cache-Control"] = "no-store"
        return response


app.add_middleware(SecurityHardeningMiddleware)


@app.exception_handler(ReceiptIQException)
async def receiptiq_exception_handler(request: Request, exc: ReceiptIQException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message, "details": exc.details},
    )


# Configure CORS with explicit method and header allowlists
if settings.BACKEND_CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.BACKEND_CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept", "X-Requested-With"],
    )

# Include API v1 router
app.include_router(api_v1_router, prefix=settings.API_V1_STR)


@app.get("/")
def root():
    """Root info endpoint."""
    return {
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "docs": None if is_prod else f"{settings.API_V1_STR}/docs",
        "health": f"{settings.API_V1_STR}/health",
        "ready": f"{settings.API_V1_STR}/ready",
    }
