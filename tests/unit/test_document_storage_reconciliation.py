from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from app.services.document_storage_reconciliation.inventory import (
    InventoryFile,
    InventoryReport,
)
from app.services.document_storage_reconciliation.reconciler import (
    reconcile_inventory,
)
from app.services.document_storage_reconciliation.references import (
    load_storage_references,
)


NOW = datetime(2026, 11, 27, 12, 0, tzinfo=timezone.utc)


def _file(name: str, modified_at: datetime) -> InventoryFile:
    return InventoryFile(
        storage_key=f"documents/2026/11/{name}",
        size_bytes=100,
        modified_at_utc=modified_at,
    )


def _inventory(*files: InventoryFile) -> InventoryReport:
    return InventoryReport(tuple(files), 0, 0, 0)


def test_reconciliation_separates_referenced_old_and_new_files():
    referenced = _file("a" * 32 + ".pdf", NOW - timedelta(days=5))
    old_orphan = _file("b" * 32 + ".pdf", NOW - timedelta(days=3))
    new_file = _file("c" * 32 + ".docx", NOW - timedelta(hours=2))

    report = reconcile_inventory(
        _inventory(referenced, old_orphan, new_file),
        {referenced.storage_key},
        now=NOW,
    )

    assert report.referenced_files == (referenced,)
    assert report.unreferenced_candidates == (old_orphan,)
    assert report.too_new_to_assess == (new_file,)
    assert report.missing_referenced_keys == ()


def test_reconciliation_reports_database_references_missing_from_storage():
    missing_key = f"documents/2025/01/{'d' * 32}.pdf"

    report = reconcile_inventory(
        _inventory(),
        {missing_key},
        now=NOW,
    )

    assert report.missing_referenced_keys == (missing_key,)
    assert report.candidate_count == 0


def test_reconciliation_keeps_exact_24_hour_boundary_as_candidate():
    exactly_24_hours = _file(
        "e" * 32 + ".pdf",
        NOW - timedelta(hours=24),
    )

    report = reconcile_inventory(
        _inventory(exactly_24_hours),
        set(),
        now=NOW,
    )

    assert report.unreferenced_candidates == (exactly_24_hours,)
    assert report.too_new_to_assess == ()


def test_reconciliation_rejects_naive_now():
    with pytest.raises(ValueError, match="timezone-aware"):
        reconcile_inventory(
            _inventory(),
            set(),
            now=datetime(2026, 11, 27, 12, 0),
        )


def test_reconciliation_rejects_age_threshold_below_24_hours():
    with pytest.raises(ValueError, match="24 hours"):
        reconcile_inventory(
            _inventory(),
            set(),
            now=NOW,
            minimum_age=timedelta(hours=23),
        )


def test_reference_loader_returns_all_storage_keys():
    db = Mock()
    result = Mock()
    scalars = Mock()

    scalars.all.return_value = [
        "documents/2026/11/a.pdf",
        "documents/2025/01/b.docx",
        "documents/2026/11/a.pdf",
    ]
    result.scalars.return_value = scalars
    db.execute.return_value = result

    references = load_storage_references(db)

    assert references == frozenset({
        "documents/2026/11/a.pdf",
        "documents/2025/01/b.docx",
    })
    db.execute.assert_called_once()


def test_reference_loader_propagates_database_errors():
    db = Mock()
    db.execute.side_effect = RuntimeError("database unavailable")

    with pytest.raises(RuntimeError, match="database unavailable"):
        load_storage_references(db)


def test_reference_loader_rejects_invalid_database_key():
    db = Mock()
    result = Mock()
    scalars = Mock()
    scalars.all.return_value = ["", None]
    result.scalars.return_value = scalars
    db.execute.return_value = result

    with pytest.raises(ValueError, match="invalid document storage key"):
        load_storage_references(db)
