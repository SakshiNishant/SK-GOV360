import inspect
import sys

import pytest

sys.path.insert(0, "backend")

from app.main import app
from app.api.routes import documents


EXPECTED_OPERATIONS = {
    ("POST", "/api/v1/documents/upload"),
    ("POST", "/api/v1/documents/{document_id}/versions"),
    ("GET", "/api/v1/documents/"),
    ("GET", "/api/v1/documents/{document_id}"),
    ("GET", "/api/v1/documents/{document_id}/versions"),
    ("GET", "/api/v1/documents/{document_id}/download"),
    (
        "GET",
        "/api/v1/documents/{document_id}/versions/"
        "{version_id}/download",
    ),
}


def test_all_document_api_operations_registered():
    schema = app.openapi()
    actual = set()

    for path, methods in schema["paths"].items():
        if path.startswith("/api/v1/documents"):
            for method in methods:
                actual.add((method.upper(), path))

    assert actual == EXPECTED_OPERATIONS


def _permission_code(endpoint, parameter_name="current_user"):
    parameter = inspect.signature(endpoint).parameters[parameter_name]
    dependency = parameter.default.dependency

    # require_permission() stores its permission code in the closure.
    closure = dependency.__closure__ or ()

    for cell in closure:
        value = cell.cell_contents
        if isinstance(value, str):
            return value

    raise AssertionError("Permission code not found.")


@pytest.mark.parametrize(
    "endpoint",
    [
        documents.upload_document,
        documents.upload_document_version,
    ],
)
def test_upload_endpoints_require_manage_permission(endpoint):
    assert _permission_code(endpoint) == "documents.manage"


@pytest.mark.parametrize(
    "endpoint",
    [
        documents.list_documents,
        documents.get_document,
        documents.list_document_versions,
        documents.download_latest_document,
        documents.download_specific_document_version,
    ],
)
def test_read_endpoints_require_view_permission(endpoint):
    assert _permission_code(endpoint) == "documents.view"


@pytest.mark.parametrize(
    "filename",
    [
        None,
        "",
        "\x00report.pdf",
        "a" * 256 + ".pdf",
    ],
)
def test_invalid_filename_is_rejected(filename):
    from fastapi import HTTPException

    with pytest.raises(HTTPException):
        documents._safe_filename(filename)


@pytest.mark.parametrize(
    "filename, expected",
    [
        ("report.pdf", "report.pdf"),
        ("folder/report.pdf", "report.pdf"),
        (r"C:\temp\report.docx", "report.docx"),
    ],
)
def test_filename_is_reduced_to_safe_basename(filename, expected):
    assert documents._safe_filename(filename) == expected


def test_document_router_prefix():
    assert documents.router.prefix == "/api/v1/documents"
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException, UploadFile

from app.api.routes import documents


class RollbackFailDB:
    def rollback(self):
        raise RuntimeError("Simulated rollback failure")


def test_archived_document_rejects_new_version(monkeypatch):
    document = SimpleNamespace(
        id=uuid4(),
        status="archived",
    )

    class FakeDB:
        def scalar(self, statement):
            return document

        def rollback(self):
            pass

    monkeypatch.setattr(
        documents.storage,
        "store_file",
        lambda **kwargs: (_ for _ in ()).throw(
            AssertionError("Storage must not be called.")
        ),
    )

    upload = UploadFile(
        filename="report.pdf",
        file=BytesIO(b"%PDF-test"),
    )

    with pytest.raises(HTTPException) as error:
        documents.upload_document_version(
            document_id=document.id,
            request=SimpleNamespace(),
            file=upload,
            current_user=SimpleNamespace(id=uuid4()),
            db=FakeDB(),
        )

    assert error.value.status_code == 409
    assert upload.file.closed


def test_invalid_version_filename_still_closes_upload():
    upload = UploadFile(
        filename=None,
        file=BytesIO(b"test"),
    )

    with pytest.raises(HTTPException) as error:
        documents.upload_document_version(
            document_id=uuid4(),
            request=SimpleNamespace(),
            file=upload,
            current_user=SimpleNamespace(id=uuid4()),
            db=RollbackFailDB(),
        )

    assert error.value.status_code == 400
    assert upload.file.closed


def test_invalid_upload_filename_still_closes_upload():
    upload = UploadFile(
        filename=None,
        file=BytesIO(b"test"),
    )

    with pytest.raises(HTTPException) as error:
        documents.upload_document(
            request=SimpleNamespace(),
            title="Test Document",
            description=None,
            category_id=None,
            file=upload,
            current_user=SimpleNamespace(id=uuid4()),
            db=RollbackFailDB(),
        )

    assert error.value.status_code == 400
    assert upload.file.closed


def test_cleanup_failures_are_logged(monkeypatch, caplog):
    def fail_delete(storage_key):
        raise OSError("Simulated storage cleanup failure.")

    monkeypatch.setattr(documents.storage, "delete", fail_delete)

    with caplog.at_level("ERROR", logger=documents.__name__):
        documents._rollback_and_remove(
            RollbackFailDB(),
            "documents/test.pdf",
        )

    assert "Document database rollback failed." in caplog.text
    assert "Document storage cleanup failed" in caplog.text

def test_committed_upload_preserves_storage_file(monkeypatch):
    class TrackingDB:
        rollback_called = False

        def rollback(self):
            self.rollback_called = True

    deleted_keys = []

    def fake_delete(storage_key):
        deleted_keys.append(storage_key)

    monkeypatch.setattr(documents.storage, "delete", fake_delete)

    db = TrackingDB()

    documents._rollback_and_remove(
        db,
        "documents/2026/11/committed.pdf",
        committed=True,
    )

    assert db.rollback_called is False
    assert deleted_keys == []
