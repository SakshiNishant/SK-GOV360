"""Shared, privacy-safe handling for FastAPI request validation errors."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.contracts.api import APIErrorResponse

def sanitize_validation_errors(errors: list[dict]) -> list[dict]:
    """Keep FastAPI's error shape while dropping submitted values/context."""
    return [
        {key: value for key, value in error.items() if key not in {"input", "ctx"}}
        for error in errors
    ]


def validation_error_response(errors: list[dict]) -> JSONResponse:
    """Build the backwards-compatible 422 response from sanitized errors."""
    envelope = APIErrorResponse(detail=sanitize_validation_errors(errors))
    return JSONResponse(
        status_code=422,
        content=envelope.model_dump(mode="json"),
    )


async def request_validation_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    # Keep the established {"detail": [...]} response for compatibility.
    return validation_error_response(exc.errors())


def install_api_error_handlers(app: FastAPI) -> None:
    """Install shared handlers without changing existing route contracts."""
    app.add_exception_handler(RequestValidationError, request_validation_handler)
