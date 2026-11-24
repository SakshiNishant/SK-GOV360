from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ai_engine.core.contracts import AIRequest
from ai_engine.core.exceptions import (
    AIConfigurationError,
    AIProviderError,
    AIUnavailableError,
    AIValidationError,
)
from ai_engine.core.registry import AIProviderRegistry
from ai_engine.services.assistant import AIAssistantService

from app.core.permissions import require_permission
from app.db.session import get_db
from app.models import User
from app.services.audit import create_audit_log


router = APIRouter(
    prefix="/api/v1/ai",
    tags=["AI Assistant"],
)

# Provider registration will be added only after provider adapters
# are implemented and tested.
ai_registry = AIProviderRegistry()
ai_assistant = AIAssistantService(ai_registry)


class AIAssistantRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(min_length=1, max_length=12000)
    language: Literal["mr", "hi", "en"] = "mr"
    max_output_tokens: int = Field(default=1000, ge=1, le=8000)


def _record_ai_audit(
    db: Session,
    current_user: User,
    request: Request,
    action_outcome: str,
    severity: str,
    language: str,
    event_metadata: dict | None = None,
):
    try:
        create_audit_log(
            db=db,
            user_id=current_user.id,
            action="AI_ASSISTANT_REQUEST",
            module="AI",
            description="AI Assistant request processed.",
            ip_address=request.client.host if request.client else None,
            request_id=request.state.request_id,
            user_agent=request.headers.get("user-agent", "")[:500] or None,
            event_category="AI",
            severity=severity,
            outcome=action_outcome,
            event_metadata={
                "language": language,
                **(event_metadata or {}),
            },
        )

        db.commit()

    except Exception as exc:
        try:
            db.rollback()
        except Exception:
            pass

        raise HTTPException(
            status_code=503,
            detail="AI audit logging is currently unavailable.",
        ) from exc


@router.post("/assistant")
async def ai_assistant_endpoint(
    payload: AIAssistantRequest,
    request: Request,
    current_user: User = Depends(
        require_permission("ai.assistant.use")
    ),
    db: Session = Depends(get_db),
):
    request_id = request.state.request_id

    ai_request = AIRequest(
        request_id=request_id,
        prompt=payload.prompt,
        language=payload.language,
        max_output_tokens=payload.max_output_tokens,
    )

    try:
        response = await ai_assistant.generate(ai_request)

        _record_ai_audit(
            db=db,
            current_user=current_user,
            request=request,
            action_outcome="SUCCESS",
            severity="INFO",
            language=payload.language,
            event_metadata={
                "provider": response.provider,
                "input_tokens": response.input_tokens,
                "output_tokens": response.output_tokens,
            },
        )

        return response.model_dump()

    except AIUnavailableError:
        _record_ai_audit(
            db=db,
            current_user=current_user,
            request=request,
            action_outcome="BLOCKED",
            severity="WARNING",
            language=payload.language,
            event_metadata={
                "reason": "AI_ENGINE_DISABLED",
            },
        )

        raise HTTPException(
            status_code=503,
            detail="AI Assistant is currently unavailable.",
        )

    except AIValidationError:
        _record_ai_audit(
            db=db,
            current_user=current_user,
            request=request,
            action_outcome="BLOCKED",
            severity="WARNING",
            language=payload.language,
            event_metadata={
                "reason": "AI_REQUEST_VALIDATION_FAILED",
            },
        )

        raise HTTPException(
            status_code=422,
            detail="AI request validation failed.",
        )

    except AIProviderError:
        _record_ai_audit(
            db=db,
            current_user=current_user,
            request=request,
            action_outcome="FAILURE",
            severity="ERROR",
            language=payload.language,
            event_metadata={
                "reason": "AI_PROVIDER_ERROR",
            },
        )

        raise HTTPException(
            status_code=502,
            detail="AI provider request failed.",
        )

    except AIConfigurationError:
        _record_ai_audit(
            db=db,
            current_user=current_user,
            request=request,
            action_outcome="FAILURE",
            severity="ERROR",
            language=payload.language,
            event_metadata={
                "reason": "AI_CONFIGURATION_ERROR",
            },
        )

        raise HTTPException(
            status_code=503,
            detail="AI service is not properly configured.",
        )
