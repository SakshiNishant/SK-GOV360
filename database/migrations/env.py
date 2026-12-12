
import os
from pathlib import Path
from logging.config import fileConfig

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import create_engine, pool
from sqlalchemy.engine import URL

# Project root
ROOT_DIR = Path(__file__).resolve().parents[2]

# Load environment variables
load_dotenv(ROOT_DIR / ".env")

# Alembic configuration
config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Database credentials and mandatory target safety guard.
target_database = os.getenv("DB_NAME")
if not target_database:
    raise RuntimeError("DB_NAME must be explicitly set before running migrations")
if target_database == "sk_gov360" and os.getenv("ALLOW_MAIN_DATABASE_MIGRATIONS") != "1":
    raise RuntimeError("Main database migration blocked. Explicit approval flag required.")
if target_database == "sk_gov360_staging" and os.getenv("ALLOW_STAGING_DATABASE_MIGRATIONS") != "1":
    raise RuntimeError("Staging database migration blocked. Set ALLOW_STAGING_DATABASE_MIGRATIONS=1 explicitly.")
if target_database not in {"sk_gov360_test", "sk_gov360", "sk_gov360_staging"}:
    raise RuntimeError(f"Unapproved migration target database: {target_database}")

database_url = URL.create(
    drivername="postgresql+psycopg",
    username=os.getenv("MIGRATION_DB_USER"),
    password=os.getenv("MIGRATION_DB_PASSWORD"),
    host=os.getenv("DB_HOST", "127.0.0.1"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=target_database,
)

# SQLAlchemy metadata
from app.db.base import Base
from app import models

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=database_url.render_as_string(hide_password=False),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        include_schemas=True,
        version_table_schema="core",
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(
        database_url,
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            include_schemas=True,
            version_table_schema="core",
        )

        with context.begin_transaction():
            context.run_migrations()

    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
