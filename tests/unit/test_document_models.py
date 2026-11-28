from pathlib import Path

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint

from app.db.base import Base
from app.models import (
    Document,
    DocumentCategory,
    DocumentChunk,
    DocumentProcessingJob,
    DocumentTag,
    DocumentVersion,
)


EXPECTED_TABLES = {
    "document_categories",
    "documents",
    "document_versions",
    "document_chunks",
    "document_tags",
    "document_processing_jobs",
}


def test_all_document_models_are_registered():
    registered = {
        table.name
        for table in Base.metadata.tables.values()
        if table.schema == "knowledge"
    }
    assert registered == EXPECTED_TABLES


def test_document_models_use_knowledge_schema():
    models = [
        DocumentCategory,
        Document,
        DocumentVersion,
        DocumentChunk,
        DocumentTag,
        DocumentProcessingJob,
    ]

    for model in models:
        assert model.__table__.schema == "knowledge"


def test_all_document_tables_have_primary_keys():
    for table_name in EXPECTED_TABLES:
        table = Base.metadata.tables[f"knowledge.{table_name}"]
        assert len(table.primary_key.columns) == 1


def test_document_constraints_are_registered():
    expected = {
        "document_categories": {"uq_knowledge_categories_slug"},
        "documents": {
            "ck_knowledge_documents_status",
            "ck_knowledge_documents_title",
        },
        "document_versions": {
            "uq_knowledge_document_version_number",
            "uq_knowledge_version_storage_key",
            "ck_knowledge_version_number",
            "ck_knowledge_version_file_size",
            "ck_knowledge_version_sha256",
            "ck_knowledge_version_processing_status",
        },
        "document_chunks": {
            "uq_knowledge_chunks_version_index",
            "ck_knowledge_chunk_index",
            "ck_knowledge_chunk_token_count",
            "ck_knowledge_chunk_page_start",
            "ck_knowledge_chunk_page_end",
            "ck_knowledge_chunk_page_range",
            "ck_knowledge_chunk_content_hash",
        },
        "document_tags": {
            "uq_knowledge_document_normalized_tag",
            "ck_knowledge_document_tag",
        },
        "document_processing_jobs": {
            "ck_knowledge_jobs_status",
            "ck_knowledge_jobs_attempts",
            "uq_knowledge_job_version_type",
        },
    }

    for table_name, expected_names in expected.items():
        table = Base.metadata.tables[f"knowledge.{table_name}"]
        actual_names = {
            constraint.name
            for constraint in table.constraints
            if constraint.name
        }
        assert expected_names.issubset(actual_names)


def test_document_foreign_key_delete_rules():
    expected = {
        "document_categories": {"SET NULL"},
        "documents": {"SET NULL", "RESTRICT"},
        "document_versions": {"RESTRICT"},
        "document_chunks": {"CASCADE"},
        "document_tags": {"CASCADE"},
        "document_processing_jobs": {"RESTRICT"},
    }

    for table_name, expected_actions in expected.items():
        table = Base.metadata.tables[f"knowledge.{table_name}"]
        actual_actions = {
            fk.ondelete
            for constraint in table.constraints
            if isinstance(constraint, ForeignKeyConstraint)
            for fk in constraint.elements
        }
        assert expected_actions.issubset(actual_actions)


def test_document_tables_have_expected_indexes():
    expected = {
        "documents": {
            "ix_knowledge_documents_status",
            "ix_knowledge_documents_category_id",
            "ix_knowledge_documents_created_at",
        },
        "document_versions": {"ix_knowledge_versions_document_id"},
        "document_chunks": {"ix_knowledge_chunks_version_id"},
        "document_tags": {"ix_knowledge_document_tags_normalized"},
        "document_processing_jobs": {
            "ix_knowledge_jobs_status_created",
            "ix_knowledge_jobs_version_id",
        },
    }

    for table_name, expected_names in expected.items():
        table = Base.metadata.tables[f"knowledge.{table_name}"]
        actual_names = {index.name for index in table.indexes}
        assert expected_names.issubset(actual_names)


def test_document_migration_revision_and_schema_safety():
    migration = Path(
        "database/migrations/versions/"
        "9e1ca5fed254_create_knowledge_document_foundation.py"
    )
    source = migration.read_text(encoding="utf-8")

    assert 'revision: str = "9e1ca5fed254"' in source or (
        "revision: str = '9e1ca5fed254'" in source
    )
    assert "c3638ed822ff" in source
    assert 'op.execute("CREATE SCHEMA knowledge")' in source
    assert "DROP SCHEMA" not in source

    for table_name in EXPECTED_TABLES:
        assert f"op.create_table('{table_name}'" in source
        assert f"op.drop_table('{table_name}'" in source
