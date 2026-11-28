from datetime import datetime, timedelta, timezone

import pytest
from unittest.mock import Mock

from app.services.document_storage_reconciliation.inventory import (
    InventoryFile,
    InventoryReport,
)
from app.services.document_storage_reconciliation.service import (
    run_document_storage_reconciliation,
)
from app.services.document_storage_reconciliation import service


NOW = datetime(2026, 11, 27, 12, 0, tzinfo=timezone.utc)


def make_file(name, age):
    return InventoryFile(
        storage_key=f"documents/2026/11/{name}",
        size_bytes=100,
        modified_at_utc=NOW - age,
    )


def test_complete_report_contains_all_five_sections(monkeypatch):
    referenced = make_file("a" * 32 + ".pdf", timedelta(days=3))
    old_orphan = make_file("b" * 32 + ".pdf", timedelta(days=2))
    new_orphan = make_file("c" * 32 + ".docx", timedelta(hours=2))
    missing_key = f"documents/2025/01/{'d' * 32}.pdf"

    inventory = InventoryReport(
        files=(referenced, old_orphan, new_orphan),
        skipped_temp_files=2,
        skipped_unexpected_entries=3,
        skipped_unsafe_entries=1,
    )

    monkeypatch.setattr(service, "build_inventory", lambda root: inventory)
    monkeypatch.setattr(
        service,
        "load_storage_references",
        lambda db: frozenset({referenced.storage_key, missing_key}),
    )

    report = run_document_storage_reconciliation(
        Mock(),
        "G:/test-storage",
        now=NOW,
    )

    # 1. Complete safe inventory
    assert report.total_files == 3
    assert report.total_size_bytes == 300
    assert report.inventory.skipped_temp_files == 2
    assert report.inventory.skipped_unexpected_entries == 3
    assert report.inventory.skipped_unsafe_entries == 1

    # 2. Files referenced by DB
    assert report.referenced_files == (referenced,)
    assert report.referenced_count == 1

    # 3. Old unreferenced files
    assert report.old_unreferenced_files == (old_orphan,)
    assert report.old_unreferenced_count == 1

    # 4. New unreferenced files
    assert report.new_unreferenced_files == (new_orphan,)
    assert report.new_unreferenced_count == 1

    # 5. DB references missing from storage
    assert report.missing_storage_keys == (missing_key,)
    assert report.missing_storage_count == 1


def test_database_failure_aborts_reconciliation(monkeypatch):
    inventory = InventoryReport((), 0, 0, 0)
    monkeypatch.setattr(service, "build_inventory", lambda root: inventory)

    def fail_database(db):
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(service, "load_storage_references", fail_database)

    with pytest.raises(RuntimeError, match="database unavailable"):
        run_document_storage_reconciliation(
            Mock(),
            "G:/test-storage",
            now=NOW,
        )


def test_inventory_failure_prevents_database_query(monkeypatch):
    def fail_inventory(root):
        raise OSError("storage unavailable")

    database_loader = Mock()
    monkeypatch.setattr(service, "build_inventory", fail_inventory)
    monkeypatch.setattr(
        service,
        "load_storage_references",
        database_loader,
    )

    with pytest.raises(OSError, match="storage unavailable"):
        run_document_storage_reconciliation(
            Mock(),
            "G:/test-storage",
            now=NOW,
        )

    database_loader.assert_not_called()
