"""Backwards-compatible common API response contracts."""

from typing import Any
from enum import StrEnum

from fastapi import HTTPException

from pydantic import BaseModel, ConfigDict, Field


class ServiceErrorCode(StrEnum):
    INVALID = "invalid"
    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    CONFLICT = "conflict"
    UNAVAILABLE = "unavailable"
    INTERNAL = "internal"


_SERVICE_ERROR_STATUS = {
    ServiceErrorCode.INVALID: 422,
    ServiceErrorCode.FORBIDDEN: 403,
    ServiceErrorCode.NOT_FOUND: 404,
    ServiceErrorCode.CONFLICT: 409,
    ServiceErrorCode.UNAVAILABLE: 503,
    ServiceErrorCode.INTERNAL: 500,
}


class ServiceError(Exception):
    """Safe service-layer error mapped to the existing ``detail`` API envelope."""

    def __init__(self, code: ServiceErrorCode, public_detail: str):
        self.code = code
        self.public_detail = public_detail
        super().__init__(public_detail)

    def to_http_exception(self) -> HTTPException:
        return HTTPException(
            status_code=_SERVICE_ERROR_STATUS[self.code],
            detail=self.public_detail,
        )


class APIErrorResponse(BaseModel):
    """Matches the established FastAPI ``{"detail": ...}`` error envelope."""

    model_config = ConfigDict(extra="forbid")
    detail: str | list[dict[str, Any]]


class PageMetadata(BaseModel):
    """Shared bounded pagination metadata; routes retain their response shapes."""

    model_config = ConfigDict(extra="forbid")
    offset: int = Field(ge=0)
    limit: int = Field(ge=1, le=200)
