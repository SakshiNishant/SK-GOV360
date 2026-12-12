
import os
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.routes.audit import router as audit_router
from app.api.routes.auth import router as auth_router
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.documents import router as documents_router
from app.api.routes.roles import router as roles_router
from app.api.routes.users import router as users_router
from app.api.routes.ai import router as ai_router
from app.api.routes import constituency
from app.api.routes.departments import router as departments_router
from app.api.routes.grievances import router as grievances_router
from app.api.routes.access_scopes import router as access_scopes_router
from app.api.routes.development_works import router as development_works_router
from app.api.routes.office_tasks import router as office_tasks_router
from app.api.routes.news_monitoring import router as news_monitoring_router
from app.api.routes.issue_monitoring import router as issue_monitoring_router
from app.api.routes.social_content import router as social_content_router
from app.api.routes.analytics import router as analytics_router
from app.api.routes.notification_preferences import router as notification_preferences_router
from app.core.config import settings
from app.core.api_errors import install_api_error_handlers
from app.core.request_size_limit import DocumentUploadSizeLimitMiddleware
from app.db.session import engine


app = FastAPI(
    title=settings.APP_NAME,
    description="Governance and Public Service Intelligence System",
    version="1.0.0",
)

cors_origins = [origin.strip().rstrip("/") for origin in os.getenv("CORS_ORIGINS", "").split(",") if origin.strip()]
if cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Content-Disposition", "Retry-After"],
    )

# Register before Request ID middleware so rejected requests also receive X-Request-ID.
app.add_middleware(DocumentUploadSizeLimitMiddleware)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    request_id = str(uuid4())

    request.state.request_id = request_id

    response = await call_next(request)

    response.headers["X-Request-ID"] = request_id

    return response


app.include_router(audit_router)
app.include_router(ai_router)
app.include_router(auth_router)
app.include_router(dashboard_router)
app.include_router(documents_router)
app.include_router(roles_router)
app.include_router(users_router)

@app.get("/health", tags=["System"])
def health_check():
    return {
        "system": settings.APP_NAME,
        "status": "healthy",
        "environment": settings.APP_ENV,
    }


@app.get("/health/database")
def database_health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "database": settings.DB_NAME,
            "status": "connected",
        }

    except SQLAlchemyError:
        return JSONResponse(
            status_code=503,
            content={
                "database": settings.DB_NAME,
                "status": "unavailable",
            },
        )

app.include_router(constituency.router)
app.include_router(departments_router)
app.include_router(grievances_router)
app.include_router(access_scopes_router)
app.include_router(office_tasks_router)
app.include_router(development_works_router)
app.include_router(news_monitoring_router)
app.include_router(issue_monitoring_router)
app.include_router(social_content_router)
app.include_router(analytics_router)
app.include_router(notification_preferences_router)


install_api_error_handlers(app)
