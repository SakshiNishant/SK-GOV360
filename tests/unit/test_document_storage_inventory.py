import os
from pathlib import Path

import pytest

from app.services.document_storage_reconciliation.inventory import (
    build_inventory,
)


def _write_document(root: Path, name: str = "a" * 32 + ".pdf") -> Path:
    folder = root / "documents" / "2026" / "11"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_bytes(b"%PDF-test")
    return path


def test_inventory_finds_valid_pdf_and_docx(tmp_path):
    pdf = _write_document(tmp_path)
    docx = _write_document(tmp_path, "b" * 32 + ".docx")

    report = build_inventory(tmp_path)

    assert report.file_count == 2
    assert report.total_size_bytes == pdf.stat().st_size + docx.stat().st_size
    assert [item.storage_key for item in report.files] == [
        f"documents/2026/11/{'a' * 32}.pdf",
        f"documents/2026/11/{'b' * 32}.docx",
    ]
    assert all(item.modified_at_utc.tzinfo is not None for item in report.files)


def test_inventory_ignores_temp_files(tmp_path):
    _write_document(tmp_path)
    _write_document(tmp_path, "c" * 32 + ".tmp")

    report = build_inventory(tmp_path)

    assert report.file_count == 1
    assert report.skipped_temp_files == 1


def test_inventory_counts_unexpected_names_and_directories(tmp_path):
    _write_document(tmp_path, "not-a-uuid.pdf")
    unexpected_dir = tmp_path / "documents" / "backup"
    unexpected_dir.mkdir(parents=True)

    report = build_inventory(tmp_path)

    assert report.file_count == 0
    assert report.skipped_unexpected_entries == 2


def test_inventory_ignores_invalid_month_directory(tmp_path):
    invalid_month = tmp_path / "documents" / "2026" / "13"
    invalid_month.mkdir(parents=True)
    (invalid_month / f"{'d' * 32}.pdf").write_bytes(b"%PDF-test")

    report = build_inventory(tmp_path)

    assert report.file_count == 0
    assert report.skipped_unexpected_entries == 1


def test_inventory_skips_symlinked_document_file_when_supported(tmp_path):
    target = _write_document(tmp_path)
    link = target.with_name("e" * 32 + ".pdf")

    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError):
        pytest.skip("File symlink creation is unavailable in this environment")

    report = build_inventory(tmp_path)

    assert report.file_count == 1
    assert report.files[0].storage_key.endswith(target.name)
    assert report.skipped_unsafe_entries == 1


def test_inventory_rejects_symlinked_storage_root_when_supported(tmp_path):
    real_root = tmp_path / "real"
    real_root.mkdir()
    link_root = tmp_path / "linked"

    try:
        os.symlink(real_root, link_root, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Directory symlink creation is unavailable in this environment")

    with pytest.raises(ValueError, match="symlink/reparse components|real directory"):
        build_inventory(link_root)


def test_inventory_missing_root_fails_closed(tmp_path):
    with pytest.raises(FileNotFoundError, match="storage root does not exist"):
        build_inventory(tmp_path / "missing")


def test_inventory_missing_documents_directory_is_empty(tmp_path):
    report = build_inventory(tmp_path)

    assert report.file_count == 0
    assert report.skipped_temp_files == 0
    assert report.skipped_unexpected_entries == 0
    assert report.skipped_unsafe_entries == 0


def test_inventory_skips_future_year_directory(tmp_path):
    future_year = tmp_path / "documents" / "9999" / "11"
    future_year.mkdir(parents=True)
    (future_year / f"{'f' * 32}.pdf").write_bytes(b"%PDF-test")

    report = build_inventory(tmp_path)

    assert report.file_count == 0
    assert report.skipped_unexpected_entries == 1


def test_inventory_rejects_symlink_in_storage_root_ancestor(tmp_path):
    real_parent = tmp_path / "real-parent"
    real_root = real_parent / "storage"
    real_root.mkdir(parents=True)

    linked_parent = tmp_path / "linked-parent"
    try:
        os.symlink(
            real_parent,
            linked_parent,
            target_is_directory=True,
        )
    except (OSError, NotImplementedError):
        pytest.skip("Directory symlink creation is unavailable in this environment")

    with pytest.raises(ValueError, match="symlink/reparse"):
        build_inventory(linked_parent / "storage")
