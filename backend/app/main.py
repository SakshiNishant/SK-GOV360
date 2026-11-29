
from uuid import uuid4

from fastapi import FastAPI, Request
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
from app.core.config import settings
from app.core.request_size_limit import DocumentUploadSizeLimitMiddleware
from app.db.session import engine


app = FastAPI(
    title=settings.APP_NAME,
    description="Governance and Public Service Intelligence System",
    version="1.0.0",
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
