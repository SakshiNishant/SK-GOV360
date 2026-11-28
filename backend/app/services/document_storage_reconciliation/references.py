"""Read-only loader for document storage references."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import DocumentVersion


def load_storage_references(db: Session) -> frozenset[str]:
    """Load every storage_key referenced by DocumentVersion.

    No status filters are applied. Database errors intentionally propagate:
    an incomplete reference set must never be treated as an empty database.
    """
    statement = select(DocumentVersion.storage_key)
    result = db.execute(statement)
    values = result.scalars().all()

    references: set[str] = set()
    for value in values:
        if not isinstance(value, str) or not value:
            raise ValueError("Database contains an invalid document storage key")
        references.add(value)

    return frozenset(references)
