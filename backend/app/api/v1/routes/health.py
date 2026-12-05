from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    """Report API process liveness; dependency readiness is intentionally separate."""
    return HealthResponse(status="ok", service="mobilitymate-api")
