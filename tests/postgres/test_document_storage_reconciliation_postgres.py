from sqlalchemy import text

from app.services.document_storage_reconciliation.references import (
    load_storage_references,
)


def test_load_storage_references_reads_only_test_database(postgres_session):
    database_name = postgres_session.execute(
        text("SELECT current_database()")
    ).scalar_one()

    assert database_name == "sk_gov360_test"

    references = load_storage_references(postgres_session)

    assert isinstance(references, frozenset)
    assert all(isinstance(key, str) and key for key in references)
