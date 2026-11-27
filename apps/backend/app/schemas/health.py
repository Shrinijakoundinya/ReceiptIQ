from typing import Optional
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Health check response schema."""

    status: str = Field(..., description="Overall service status (healthy, degraded, unhealthy)")
    service: str = Field(..., description="Application service name")
    version: str = Field(..., description="Application version")
    database: str = Field(..., description="Database connection status")
    environment: str = Field(..., description="Active environment name")
