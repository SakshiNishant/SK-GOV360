import inspect
import sys

import pytest

sys.path.insert(0, "backend")

from app.main import app
from app.api.routes import documents
from app.core.access_scope import GeographyLevel, GeographyScope, OrganizationLevel, OrganizationScope, ScopeGrant
from app.contracts.data_access import SourceDataClassification, document_source_classification


class FakeDocumentScopeResolver:
    def __init__(self, grants=(), super_admin=False):
        self.grants = grants
        self.super_admin = super_admin

    def is_super_admin(self, user_id):
        return self.super_admin

    def resolve(self, user_id):
        return self.grants

    def is_record_assigned(self, user_id, resource_type, record_id):
        return None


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


def test_document_scope_requires_one_exact_combined_assignment():
    from uuid import uuid4

    constituency_id = uuid4()
    department_id = uuid4()
    user = SimpleNamespace(id=uuid4())
    document = SimpleNamespace(document_metadata={
        "access_scope": {
            "geography": {"level": "constituency", "identifier": str(constituency_id)},
            "organization": {"level": "department", "identifier": str(department_id)},
        },
        "data_classification": "unclassified",
    }, id=uuid4())
    split_grants = [
        ScopeGrant(geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(constituency_id))),
        ScopeGrant(organization=OrganizationScope(OrganizationLevel.DEPARTMENT, str(department_id))),
    ]

    with pytest.raises(HTTPException) as error:
        documents._require_document_scope(document, user, FakeDocumentScopeResolver(split_grants))
    assert error.value.status_code == 403

    matching = ScopeGrant(
        geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(constituency_id)),
        organization=OrganizationScope(OrganizationLevel.DEPARTMENT, str(department_id)),
    )
    documents._require_document_scope(document, user, FakeDocumentScopeResolver([matching]))


def test_unscoped_legacy_document_is_denied_except_to_super_admin():
    from types import SimpleNamespace
    from uuid import uuid4
    from fastapi import HTTPException

    document = SimpleNamespace(document_metadata={}, id=uuid4())
    user = SimpleNamespace(id=uuid4())
    with pytest.raises(HTTPException) as error:
        documents._require_document_scope(document, user, FakeDocumentScopeResolver())
    assert error.value.status_code == 403

    documents._require_document_scope(document, user, FakeDocumentScopeResolver(super_admin=True))


def test_document_scope_query_compiles_without_database_access():
    from sqlalchemy import select
    from sqlalchemy.dialects import postgresql
    from uuid import uuid4
    from app.models import Document

    grant = ScopeGrant(
        geography=GeographyScope(GeographyLevel.CONSTITUENCY, str(uuid4())),
        organization=OrganizationScope(OrganizationLevel.DEPARTMENT, str(uuid4())),
    )
    statement = documents._apply_document_list_scope(
        select(Document), SimpleNamespace(id=uuid4()), FakeDocumentScopeResolver([grant])
    )
    compiled = str(statement.compile(dialect=postgresql.dialect()))

    assert "document_metadata" in compiled
    assert "->>" in compiled


def test_document_classification_defaults_to_unclassified():
    document = SimpleNamespace(document_metadata={})
    assert document_source_classification(document) is SourceDataClassification.UNCLASSIFIED
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException, UploadFile

from app.api.routes import documents


class RollbackFailDB:
    def rollback(self):
        raise RuntimeError("Simulated rollback failure")


class FakeSuperAdminScopeResolver:
    def is_super_admin(self, user_id):
        return True

    def resolve(self, user_id):
        return ()

    def is_record_assigned(self, user_id, resource_type, record_id):
        return None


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
            scope_resolver=FakeSuperAdminScopeResolver(),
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

    assert db.rollback_called is True
    assert deleted_keys == []


class SuccessfulUploadFakeDB:
    def __init__(self, scalar_results=None):
        self.scalar_results = list(scalar_results or [])
        self.added = []
        self.flush_count = 0
        self.commit_called = False
        self.rollback_called = False

    def scalar(self, statement):
        if not self.scalar_results:
            raise AssertionError("Unexpected database scalar() call.")
        return self.scalar_results.pop(0)

    def add(self, instance):
        self.added.append(instance)

    def flush(self):
        self.flush_count += 1
        for instance in self.added:
            if getattr(instance, "id", None) is None:
                instance.id = uuid4()

    def commit(self):
        self.commit_called = True

    def refresh(self, instance):
        pass

    def rollback(self):
        self.rollback_called = True


def _successful_upload_fakes(monkeypatch):
    stored = SimpleNamespace(
        storage_key="documents/test-upload.pdf",
        mime_type="application/pdf",
        file_size_bytes=9,
        sha256="a" * 64,
    )
    enqueued_versions = []

    monkeypatch.setattr(
        documents.storage,
        "store_file",
        lambda **kwargs: stored,
    )
    monkeypatch.setattr(
        documents,
        "_record_document_audit",
        lambda **kwargs: None,
    )
    monkeypatch.setattr(
        documents,
        "enqueue_document_processing_job",
        lambda db, version: enqueued_versions.append(version),
    )

    request = SimpleNamespace(
        client=None,
        state=SimpleNamespace(request_id="test-request-id"),
        headers={"user-agent": "pytest"},
    )
    current_user = SimpleNamespace(id=uuid4())

    return stored, enqueued_versions, request, current_user


def test_upload_document_enqueues_processing_job(monkeypatch):
    stored, enqueued_versions, request, current_user = (
        _successful_upload_fakes(monkeypatch)
    )
    db = SuccessfulUploadFakeDB()
    upload = UploadFile(
        filename="report.pdf",
        file=BytesIO(b"%PDF-test"),
        headers={"content-type": "application/pdf"},
    )

    result = documents.upload_document(
        request=request,
        title="Test Document",
        description=None,
        category_id=None,
        geography_level=None,
        constituency_id=None,
        geography_name=None,
        organization_level=None,
        department_id=None,
        office_id=None,
        file=upload,
        current_user=current_user,
        db=db,
        scope_resolver=FakeSuperAdminScopeResolver(),
    )

    assert result["message"] == "Document uploaded successfully."
    assert result["version"]["processing_status"] == "pending"
    assert len(enqueued_versions) == 1
    assert str(enqueued_versions[0].document_id) == result["document"]["id"]
    assert enqueued_versions[0].version_number == 1
    assert enqueued_versions[0].storage_key == stored.storage_key
    assert db.commit_called is True
    assert db.rollback_called is False
    assert upload.file.closed



@pytest.mark.parametrize("endpoint_kind", ["document", "version"])
@pytest.mark.parametrize("failure_kind", ["commit", "refresh"])
def test_upload_failure_preserves_transaction_and_storage_safely(
    monkeypatch,
    endpoint_kind,
    failure_kind,
):
    document = SimpleNamespace(
        id=uuid4(),
        status="draft",
        updated_by=None,
    )
    stored, enqueued_versions, request, current_user = (
        _successful_upload_fakes(monkeypatch)
    )

    class FailureDB(SuccessfulUploadFakeDB):
        def commit(self):
            self.commit_called = True
            if failure_kind == "commit":
                raise RuntimeError("Simulated commit failure.")

        def refresh(self, instance):
            if failure_kind == "refresh":
                raise RuntimeError("Simulated refresh failure.")

    db = FailureDB(scalar_results=[document, 1] if endpoint_kind == "version" else [])
    deleted_keys = []
    monkeypatch.setattr(
        documents.storage,
        "delete",
        lambda key: deleted_keys.append(key),
    )

    upload = UploadFile(
        filename="failure-test.pdf",
        file=BytesIO(b"%PDF-test"),
        headers={"content-type": "application/pdf"},
    )

    with pytest.raises(HTTPException) as error:
        if endpoint_kind == "document":
            documents.upload_document(
                request=request,
                title="Failure Test",
                description=None,
                category_id=None,
                geography_level=None,
                constituency_id=None,
                geography_name=None,
                organization_level=None,
                department_id=None,
                office_id=None,
                file=upload,
                current_user=current_user,
                db=db,
                scope_resolver=FakeSuperAdminScopeResolver(),
            )
        else:
            documents.upload_document_version(
                document_id=document.id,
                request=request,
                file=upload,
                current_user=current_user,
                db=db,
                scope_resolver=FakeSuperAdminScopeResolver(),
            )

    assert error.value.status_code == 500
    assert db.rollback_called is True
    assert upload.file.closed
    assert len(enqueued_versions) == 1

    if failure_kind == "commit":
        assert db.commit_called is True
        assert deleted_keys == []
    else:
        assert db.commit_called is False
        assert deleted_keys == [stored.storage_key]

def test_upload_document_version_enqueues_processing_job(monkeypatch):
    document = SimpleNamespace(
        id=uuid4(),
        status="draft",
        updated_by=None,
    )
    stored, enqueued_versions, request, current_user = (
        _successful_upload_fakes(monkeypatch)
    )
    db = SuccessfulUploadFakeDB(scalar_results=[document, 1])
    upload = UploadFile(
        filename="report-v2.pdf",
        file=BytesIO(b"%PDF-test"),
        headers={"content-type": "application/pdf"},
    )

    result = documents.upload_document_version(
        document_id=document.id,
        request=request,
        file=upload,
        current_user=current_user,
        db=db,
        scope_resolver=FakeSuperAdminScopeResolver(),
    )

    assert result["message"] == "Document version uploaded successfully."
    assert result["version"]["version_number"] == 2
    assert result["version"]["processing_status"] == "pending"
    assert len(enqueued_versions) == 1
    assert enqueued_versions[0].document_id == document.id
    assert enqueued_versions[0].version_number == 2
    assert enqueued_versions[0].storage_key == stored.storage_key
    assert document.updated_by == current_user.id
    assert db.commit_called is True
    assert db.rollback_called is False
    assert upload.file.closed
