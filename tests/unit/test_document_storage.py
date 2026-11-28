import io
import zipfile

import pytest

from app.services.document_storage import (
    DocumentStorageError,
    DocumentStorageManager,
    GoogleDriveStorageProvider,
    LocalStorageProvider,
    MAX_DOCUMENT_SIZE_BYTES,
    PDF_MIME,
    DOCX_MIME,
)


def make_valid_docx():
    buffer = io.BytesIO()

    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0"?><Types></Types>',
        )
        archive.writestr(
            "word/document.xml",
            '<?xml version="1.0"?><document></document>',
        )

    buffer.seek(0)
    return buffer


def test_valid_pdf_is_stored_with_sha256(tmp_path):
    provider = LocalStorageProvider(tmp_path)
    content = b"%PDF-1.7\nsample document content"

    result = provider.store_file(
        io.BytesIO(content),
        "report.pdf",
        PDF_MIME,
    )

    stored_path = provider.resolve(result.storage_key)

    assert stored_path.read_bytes() == content
    assert result.file_size_bytes == len(content)
    assert len(result.sha256) == 64
    assert result.mime_type == PDF_MIME


def test_valid_docx_is_stored(tmp_path):
    provider = LocalStorageProvider(tmp_path)

    result = provider.store_file(
        make_valid_docx(),
        "report.docx",
        DOCX_MIME,
    )

    assert provider.resolve(result.storage_key).is_file()
    assert result.mime_type == DOCX_MIME


def test_rejects_unsupported_extension(tmp_path):
    provider = LocalStorageProvider(tmp_path)

    with pytest.raises(DocumentStorageError):
        provider.store_file(
            io.BytesIO(b"some content"),
            "report.exe",
            "application/octet-stream",
        )


def test_rejects_mime_mismatch(tmp_path):
    provider = LocalStorageProvider(tmp_path)

    with pytest.raises(DocumentStorageError):
        provider.store_file(
            io.BytesIO(b"%PDF-1.7\ncontent"),
            "report.pdf",
            "text/plain",
        )


def test_rejects_fake_pdf_signature(tmp_path):
    provider = LocalStorageProvider(tmp_path)

    with pytest.raises(DocumentStorageError):
        provider.store_file(
            io.BytesIO(b"this is not a pdf"),
            "report.pdf",
            PDF_MIME,
        )

    assert list(tmp_path.rglob("*.tmp")) == []


def test_rejects_invalid_docx_archive(tmp_path):
    provider = LocalStorageProvider(tmp_path)

    with pytest.raises(DocumentStorageError):
        provider.store_file(
            io.BytesIO(b"PK-not-a-real-docx"),
            "report.docx",
            DOCX_MIME,
        )


def test_rejects_empty_file(tmp_path):
    provider = LocalStorageProvider(tmp_path)

    with pytest.raises(DocumentStorageError):
        provider.store_file(
            io.BytesIO(b""),
            "empty.pdf",
            PDF_MIME,
        )


def test_rejects_file_over_25_mb(tmp_path):
    provider = LocalStorageProvider(tmp_path)
    oversized_content = b"%PDF-" + (
        b"x" * MAX_DOCUMENT_SIZE_BYTES
    )

    with pytest.raises(DocumentStorageError):
        provider.store_file(
            io.BytesIO(oversized_content),
            "large.pdf",
            PDF_MIME,
        )

    assert list(tmp_path.rglob("*.tmp")) == []


def test_storage_key_does_not_use_original_filename(tmp_path):
    provider = LocalStorageProvider(tmp_path)

    result = provider.store_file(
        io.BytesIO(b"%PDF-1.7\ncontent"),
        "../../unsafe-name.pdf",
        PDF_MIME,
    )

    assert ".." not in result.storage_key
    assert "unsafe-name" not in result.storage_key
    assert provider.resolve(result.storage_key).is_file()


def test_rejects_path_traversal_storage_key(tmp_path):
    provider = LocalStorageProvider(tmp_path)

    with pytest.raises(DocumentStorageError):
        provider.resolve("../../outside.txt")


def test_delete_removes_stored_file(tmp_path):
    provider = LocalStorageProvider(tmp_path)

    result = provider.store_file(
        io.BytesIO(b"%PDF-1.7\ncontent"),
        "report.pdf",
        PDF_MIME,
    )

    stored_path = provider.resolve(result.storage_key)
    assert stored_path.exists()

    provider.delete(result.storage_key)

    assert not stored_path.exists()


def test_google_drive_provider_is_disabled():
    provider = GoogleDriveStorageProvider()

    assert provider.enabled is False

    with pytest.raises(DocumentStorageError):
        provider.store_file()


def test_storage_manager_defaults_to_local(tmp_path):
    manager = DocumentStorageManager(local_root=tmp_path)

    assert manager.provider_name == "local"
    assert isinstance(manager.provider, LocalStorageProvider)


def test_storage_manager_rejects_unknown_provider():
    with pytest.raises(DocumentStorageError):
        DocumentStorageManager(provider="unknown")


def test_google_drive_manager_does_not_connect():
    manager = DocumentStorageManager(provider="google_drive")

    assert manager.provider_name == "google_drive"

    with pytest.raises(DocumentStorageError):
        manager.provider.store_file()

def test_rejects_docx_with_too_many_zip_entries(tmp_path):
    provider = LocalStorageProvider(tmp_path)
    buffer = io.BytesIO()

    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<document/>")

        for index in range(4999):
            archive.writestr(
                f"custom/entry_{index}.bin",
                b"x",
            )

    buffer.seek(0)

    with pytest.raises(DocumentStorageError):
        provider.store_file(
            buffer,
            "too_many_entries.docx",
            DOCX_MIME,
        )

    assert list(tmp_path.rglob("*.docx")) == []
    assert list(tmp_path.rglob("*.tmp")) == []


def test_rejects_docx_with_unsafe_compression_ratio(tmp_path):
    provider = LocalStorageProvider(tmp_path)
    buffer = io.BytesIO()

    with zipfile.ZipFile(
        buffer,
        "w",
        compression=zipfile.ZIP_DEFLATED,
    ) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<document/>")
        archive.writestr(
            "word/payload.bin",
            b"\x00" * (300 * 1024),
        )

    buffer.seek(0)

    with pytest.raises(DocumentStorageError):
        provider.store_file(
            buffer,
            "high_compression.docx",
            DOCX_MIME,
        )

    assert list(tmp_path.rglob("*.docx")) == []
    assert list(tmp_path.rglob("*.tmp")) == []

def test_rejects_symlinked_storage_directory(tmp_path):
    storage_root = tmp_path / "storage"
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()

    provider = LocalStorageProvider(storage_root)
    link = provider.root / "documents"

    try:
        link.symlink_to(outside_dir, target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Symlink creation is unavailable: {exc}")

    with pytest.raises(DocumentStorageError):
        provider.store_file(
            io.BytesIO(b"%PDF-1.7\ncontent"),
            "report.pdf",
            PDF_MIME,
        )

    assert list(outside_dir.iterdir()) == []


def test_resolve_and_delete_reject_symlinked_file(tmp_path):
    provider = LocalStorageProvider(tmp_path / "storage")
    outside_file = tmp_path / "outside.pdf"
    outside_file.write_bytes(b"%PDF-1.7\noutside")

    link_parent = provider.root / "documents" / "2026" / "11"
    link_parent.mkdir(parents=True)
    link = link_parent / "linked.pdf"

    try:
        link.symlink_to(outside_file)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Symlink creation is unavailable: {exc}")

    storage_key = "documents/2026/11/linked.pdf"

    with pytest.raises(DocumentStorageError):
        provider.resolve(storage_key)

    with pytest.raises(DocumentStorageError):
        provider.delete(storage_key)

    assert outside_file.read_bytes() == b"%PDF-1.7\noutside"




def test_rejects_symlinked_storage_root_parent(tmp_path):
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()

    redirected_parent = tmp_path / "redirected"

    try:
        redirected_parent.symlink_to(
            outside_dir,
            target_is_directory=True,
        )
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Symlink creation is unavailable: {exc}")

    with pytest.raises(DocumentStorageError):
        LocalStorageProvider(redirected_parent / "documents")

    assert list(outside_dir.iterdir()) == []


def test_rejects_symlinked_storage_root_itself(tmp_path):
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()

    redirected_root = tmp_path / "redirected"

    try:
        redirected_root.symlink_to(
            outside_dir,
            target_is_directory=True,
        )
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Symlink creation is unavailable: {exc}")

    with pytest.raises(DocumentStorageError):
        LocalStorageProvider(redirected_root)

    assert list(outside_dir.iterdir()) == []



def test_rejects_reparse_point_in_storage_root_parent(tmp_path, monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    import stat

    redirected_parent = tmp_path / "redirected"
    configured_root = redirected_parent / "documents"

    original_lstat = Path.lstat

    def simulated_lstat(path):
        if path == redirected_parent:
            return SimpleNamespace(
                st_mode=stat.S_IFDIR | 0o755,
                st_file_attributes=0x400,
            )
        return original_lstat(path)

    monkeypatch.setattr(Path, "lstat", simulated_lstat)

    with pytest.raises(DocumentStorageError, match="reparse points"):
        LocalStorageProvider(configured_root)


def test_rejects_reparse_point_at_storage_root(tmp_path, monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    import stat

    configured_root = tmp_path / "documents"
    original_lstat = Path.lstat

    def simulated_lstat(path):
        if path == configured_root:
            return SimpleNamespace(
                st_mode=stat.S_IFDIR | 0o755,
                st_file_attributes=0x400,
            )
        return original_lstat(path)

    monkeypatch.setattr(Path, "lstat", simulated_lstat)

    with pytest.raises(DocumentStorageError, match="reparse points"):
        LocalStorageProvider(configured_root)



@pytest.mark.parametrize(
    "storage_key",
    [
        r"\\outside\\file.pdf",
        r"\\?\\C:\\outside\\file.pdf",
        r"C:\\outside\\file.pdf",
        r"C:outside\\file.pdf",
        r"documents\\2026\\11\\file.pdf",
    ],
)
def test_rejects_windows_rooted_or_backslash_storage_keys(tmp_path, storage_key):
    provider = LocalStorageProvider(tmp_path)

    with pytest.raises(DocumentStorageError):
        provider.resolve(storage_key)


def test_rejects_duplicate_docx_zip_entries(tmp_path):
    provider = LocalStorageProvider(tmp_path)
    buffer = io.BytesIO()

    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<document>first</document>")
        archive.writestr("word/document.xml", "<document>second</document>")

    buffer.seek(0)

    with pytest.raises(DocumentStorageError, match="duplicate paths"):
        provider.store_file(
            buffer,
            "duplicate.docx",
            DOCX_MIME,
        )

    assert list(tmp_path.rglob("*.docx")) == []
    assert list(tmp_path.rglob("*.tmp")) == []
