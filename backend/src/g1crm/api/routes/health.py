"""Health endpoints.

- ``GET /health``: liveness. Touches no database or external service.
- ``GET /health/db``: ``Database.ping`` (``SELECT 1`` on a pooled ``crm_app`` connection,
  no unit of work and no tenant context). Returns 503 when the database is unreachable,
  too slow or not configured. The response never contains credentials, host names or
  exception text; the log records only the exception type.

Both are public (``g1crm.api.public_routes``). The middleware adds the 3.10.2 headers.
"""

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel

from g1crm.api.deps import get_optional_database
from g1crm.shared.db.engine import Database

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"]


class DatabaseHealthResponse(BaseModel):
    status: Literal["ok", "error"]
    database: Literal["ok", "unavailable", "not_configured"]


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get(
    "/health/db",
    response_model=DatabaseHealthResponse,
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": DatabaseHealthResponse}},
)
async def database_health(
    response: Response,
    database: Annotated[Database | None, Depends(get_optional_database)],
) -> DatabaseHealthResponse:
    if database is None:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return DatabaseHealthResponse(status="error", database="not_configured")

    try:
        await database.ping()
    except Exception as exc:  # any failure means "unavailable"; details stay out of the response
        logger.warning("Database health check failed (%s)", type(exc).__name__)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return DatabaseHealthResponse(status="error", database="unavailable")

    return DatabaseHealthResponse(status="ok", database="ok")
