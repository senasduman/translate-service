"""Process health endpoints."""

from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel, ConfigDict

from translaguard.application.health import ReadinessProbe, ReadinessReport

router = APIRouter(prefix="/health", tags=["health"])


class LivenessResponse(BaseModel):
    """Public response proving that the HTTP process is alive."""

    model_config = ConfigDict(frozen=True)

    status: Literal["ok"] = "ok"


@router.get(
    "/live",
    response_model=LivenessResponse,
    summary="Check process liveness",
)
async def get_liveness() -> LivenessResponse:
    """Return without contacting databases, caches, or AI providers."""

    return LivenessResponse()


class ReadinessResponse(BaseModel):
    """Public summary of whether required dependencies answer health checks."""

    model_config = ConfigDict(frozen=True)

    status: Literal["ready", "not_ready"]
    dependencies: dict[
        Literal["postgres", "redis"], Literal["available", "unavailable"]
    ]


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Check required dependency readiness",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse}},
)
async def get_readiness(request: Request, response: Response) -> ReadinessResponse:
    """Return 503 when PostgreSQL or Redis cannot complete its probe."""

    probe: ReadinessProbe | None = getattr(request.app.state, "readiness_probe", None)
    report = (
        await probe.check()
        if probe is not None
        else ReadinessReport(postgres_available=False, redis_available=False)
    )
    response.status_code = (
        status.HTTP_200_OK if report.is_ready else status.HTTP_503_SERVICE_UNAVAILABLE
    )
    return ReadinessResponse(
        status="ready" if report.is_ready else "not_ready",
        dependencies={
            "postgres": (
                "available" if report.postgres_available else "unavailable"
            ),
            "redis": "available" if report.redis_available else "unavailable",
        },
    )
