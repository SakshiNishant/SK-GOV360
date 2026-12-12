import os
from pathlib import Path
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session
from dotenv import load_dotenv

from app.core.config import settings
from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.main import app
from app.models import Role, User, UserRole


TEST_DATABASE_NAME = "sk_gov360_test"


@pytest.fixture(scope="session")
def postgres_engine():
    # Safety guard: never allow PostgreSQL tests against production/dev DB.
    if TEST_DATABASE_NAME != "sk_gov360_test":
        raise RuntimeError("Unsafe PostgreSQL test database configuration")

    if TEST_DATABASE_NAME == "sk_gov360":
        raise RuntimeError("Tests must never connect to the main database")

    database_url = URL.create(
        drivername="postgresql+psycopg",
        username=settings.DB_USER,
        password=settings.DB_PASSWORD,
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        database=TEST_DATABASE_NAME,
    )

    engine = create_engine(
        database_url,
        pool_pre_ping=True,
    )

    try:
        with engine.connect() as connection:
            actual_database = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()

            if actual_database != TEST_DATABASE_NAME:
                raise RuntimeError(
                    f"Unsafe database connection: {actual_database}"
                )

        yield engine

    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def postgres_migrator_engine():
    """Privileged test-only connection for simulating operator-owned state changes."""
    root_dir = Path(__file__).resolve().parents[2]
    load_dotenv(root_dir / ".env")
    username = os.getenv("MIGRATION_DB_USER")
    password = os.getenv("MIGRATION_DB_PASSWORD")
    if not username or not password:
        pytest.skip("Migration-role credentials are required for privileged state-transition tests.")

    database_url = URL.create(
        drivername="postgresql+psycopg",
        username=username,
        password=password,
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=TEST_DATABASE_NAME,
    )
    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            actual_database = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()
            if actual_database != TEST_DATABASE_NAME:
                raise RuntimeError(f"Unsafe privileged test connection: {actual_database}")
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def postgres_session(postgres_engine):
    connection = postgres_engine.connect()
    outer_transaction = connection.begin()

    db = Session(
        bind=connection,
        autoflush=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )

    try:
        yield db

    finally:
        db.close()

        if outer_transaction.is_active:
            outer_transaction.rollback()

        connection.close()


@pytest.fixture
def postgres_context(postgres_session):
    db = postgres_session

    # Serialize role bootstrap in case PostgreSQL tests are run in parallel.
    db.execute(text("SELECT pg_advisory_xact_lock(720360, 2)"))

    super_admin_role = db.scalar(
        select(Role).where(Role.name == "Super Admin")
    )

    if super_admin_role is None:
        super_admin_role = Role(
            name="Super Admin",
            description="PostgreSQL integration test administrator",
            is_system_role=True,
        )
        db.add(super_admin_role)
        db.flush()
    elif not super_admin_role.is_system_role:
        raise RuntimeError(
            "The existing Super Admin role is not marked as a system role"
        )

    admin_user = User(
        full_name="PostgreSQL Test Administrator",
        username=f"pg_test_admin_{uuid4().hex}",
        password_hash="not-a-real-password-hash",
        is_active=True,
        # Super Admin authority is derived from UserRole membership.
        is_super_admin=False,
    )

    db.add(admin_user)
    db.flush()

    db.add(
        UserRole(
            user_id=admin_user.id,
            role_id=super_admin_role.id,
        )
    )

    db.flush()
    db.commit()

    return {
        "db": db,
        "admin_user": admin_user,
        "super_admin_role": super_admin_role,
    }


@pytest.fixture
def postgres_client(postgres_context):
    db = postgres_context["db"]
    admin_user = postgres_context["admin_user"]

    def override_get_db():
        try:
            yield db
        finally:
            # Roll back any unfinished savepoint after each request.
            db.rollback()

    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(
            app,
            raise_server_exceptions=False,
        ) as client:
            yield client

    finally:
        app.dependency_overrides.clear()
