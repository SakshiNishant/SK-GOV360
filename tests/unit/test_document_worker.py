from types import SimpleNamespace
from pathlib import Path
from uuid import uuid4

import pytest

from app.models import DocumentChunk, DocumentProcessingJob, DocumentVersion
from app.services.document_processing import worker
from app.services.document_processing.chunker import TextChunk, TextSegment


class FakeWorkerDB:
    def __init__(self, version=None, job=None):
        self.version = version
        self.job = job
        self.added = []
        self.events = []
        self.committed = False
        self.rolled_back = False
        self.closed = False
        self.flushed = False

    def scalar(self, statement):
        self.events.append("scalar")
        return self.version

    def execute(self, statement):
        self.events.append("execute")
        return None

    def add(self, instance):
        self.events.append("add")
        self.added.append(instance)

    def get(self, model, record_id):
        if model is DocumentProcessingJob:
            return self.job
        if model is DocumentVersion:
            return self.version
        return None

    def flush(self):
        self.flushed = True

    def commit(self):
        self.committed = True

    def rollback(self):
        self.events.append("rollback")
        self.rolled_back = True

    def close(self):
        self.closed = True


def make_chunk():
    return TextChunk(
        chunk_index=0,
        content="Document text for worker testing.",
        content_hash="a" * 64,
        page_start=1,
        page_end=1,
        token_count=5,
    )


def test_persist_result_rejects_lost_lease_before_touching_version(monkeypatch):
    db = FakeWorkerDB(version=SimpleNamespace(processing_status="processing"))
    monkeypatch.setattr(worker, "create_worker_session", lambda: db)

    def reject_completion(*args, **kwargs):
        db.events.append("complete_job")
        return False

    monkeypatch.setattr(worker, "complete_job", reject_completion)

    result = worker._persist_result(
        uuid4(), uuid4(), "worker-1", 1, [make_chunk()], {"extractor": "test"}
    )

    assert result is False
    assert db.events == ["complete_job", "rollback"]
    assert db.added == []
    assert not db.committed
    assert db.rolled_back
    assert db.closed


def test_persist_result_saves_chunks_after_lease_validation(monkeypatch):
    version = SimpleNamespace(processing_status="processing")
    db = FakeWorkerDB(version=version)
    monkeypatch.setattr(worker, "create_worker_session", lambda: db)

    def accept_completion(*args, **kwargs):
        db.events.append("complete_job")
        return True

    monkeypatch.setattr(worker, "complete_job", accept_completion)

    result = worker._persist_result(
        uuid4(), uuid4(), "worker-1", 2, [make_chunk()], {"extractor": "test"}
    )

    assert result is True
    assert db.events.index("complete_job") < db.events.index("scalar")
    assert len(db.added) == 1
    assert isinstance(db.added[0], DocumentChunk)
    assert version.processing_status == "completed"
    assert db.flushed
    assert db.committed
    assert not db.rolled_back
    assert db.closed


def test_persist_result_rolls_back_if_version_missing(monkeypatch):
    db = FakeWorkerDB(version=None)
    monkeypatch.setattr(worker, "create_worker_session", lambda: db)
    monkeypatch.setattr(worker, "complete_job", lambda *a, **k: True)

    with pytest.raises(worker.DocumentProcessingError) as exc:
        worker._persist_result(
            uuid4(), uuid4(), "worker-1", 1, [make_chunk()], {}
        )

    assert exc.value.code == "DOCUMENT_VERSION_NOT_FOUND"
    assert db.added == []
    assert not db.committed
    assert db.rolled_back
    assert db.closed


@pytest.mark.parametrize(
    ("job_status", "expected"),
    [("queued", "pending"), ("failed", "failed")],
)
def test_record_failure_updates_version_status(monkeypatch, job_status, expected):
    job = SimpleNamespace(status=job_status)
    version = SimpleNamespace(processing_status="processing")
    db = FakeWorkerDB(version=version, job=job)

    monkeypatch.setattr(worker, "create_worker_session", lambda: db)
    monkeypatch.setattr(worker, "fail_job", lambda *a, **k: True)

    result = worker._record_failure(
        uuid4(), uuid4(), "worker-1", 1,
        "EXTRACTION_FAILED", "Test extraction failure"
    )

    assert result
    assert version.processing_status == expected
    assert db.committed
    assert not db.rolled_back
    assert db.closed


def test_record_failure_does_not_update_version_if_lease_lost(monkeypatch):
    version = SimpleNamespace(processing_status="processing")
    job = SimpleNamespace(status="queued")
    db = FakeWorkerDB(version=version, job=job)

    monkeypatch.setattr(worker, "create_worker_session", lambda: db)
    monkeypatch.setattr(worker, "fail_job", lambda *a, **k: False)

    result = worker._record_failure(
        uuid4(), uuid4(), "worker-1", 1,
        "EXTRACTION_FAILED", "Test extraction failure"
    )

    assert result is False
    assert version.processing_status == "processing"
    assert not db.committed
    assert db.rolled_back
    assert db.closed

def test_extract_segments_uses_subprocess(monkeypatch, tmp_path):
    file_path = tmp_path / "sample.docx"
    segments = [SimpleNamespace(text="Sample document text")]
    metadata = {"extractor": "docx", "paragraph_count": 1}
    calls = []

    def fake_extract(path, filename):
        calls.append((path, filename))
        return segments, metadata

    monkeypatch.setattr(worker, "extract_in_subprocess", fake_extract)

    version = SimpleNamespace(original_filename="sample.docx")

    result = worker._extract_segments(version, file_path)

    assert result == (segments, metadata)
    assert calls == [(file_path, "sample.docx")]


def test_extract_segments_maps_subprocess_error(monkeypatch, tmp_path):
    def fake_extract(path, filename):
        raise worker.ExtractionProcessError(
            "EXTRACTION_TIMEOUT",
            "Extraction timed out.",
        )

    monkeypatch.setattr(worker, "extract_in_subprocess", fake_extract)

    version = SimpleNamespace(original_filename="sample.pdf")

    with pytest.raises(worker.DocumentProcessingError) as exc:
        worker._extract_segments(version, tmp_path / "sample.pdf")

    assert exc.value.code == "EXTRACTION_TIMEOUT"
    assert "Extraction timed out." in str(exc.value)



def test_run_worker_rolls_back_claim_if_shutdown_arrives_during_claim(monkeypatch):
    handlers = {}
    db = FakeWorkerDB()
    processed = []

    def fake_signal(signum, handler):
        handlers[signum] = handler

    monkeypatch.setattr(worker.signal, "signal", fake_signal)
    monkeypatch.setattr(worker, "create_worker_session", lambda: db)
    monkeypatch.setattr(worker, "recover_stale_jobs", lambda session: 0)

    def claim_during_shutdown(*args, **kwargs):
        handlers[worker.signal.SIGTERM](worker.signal.SIGTERM, None)
        return SimpleNamespace(
            id=uuid4(),
            document_version_id=uuid4(),
            lease_generation=1,
        )

    monkeypatch.setattr(worker, "claim_next_job", claim_during_shutdown)
    monkeypatch.setattr(
        worker,
        "process_claimed_job",
        lambda *args, **kwargs: processed.append(args),
    )

    worker.run_worker(poll_seconds=1)

    assert processed == []
    assert db.rolled_back


def test_run_worker_finishes_active_job_then_stops_claiming(monkeypatch):
    handlers = {}
    db = FakeWorkerDB()
    claim_calls = []
    processed = []

    def fake_signal(signum, handler):
        handlers[signum] = handler

    monkeypatch.setattr(worker.signal, "signal", fake_signal)
    monkeypatch.setattr(worker, "create_worker_session", lambda: db)
    monkeypatch.setattr(worker, "recover_stale_jobs", lambda session: 0)

    def claim_one_job(*args, **kwargs):
        claim_calls.append(True)
        return SimpleNamespace(
            id=uuid4(),
            document_version_id=uuid4(),
            lease_generation=1,
        )

    def finish_active_job(*args, **kwargs):
        processed.append(args)
        handlers[worker.signal.SIGTERM](worker.signal.SIGTERM, None)
        return True

    monkeypatch.setattr(worker, "claim_next_job", claim_one_job)
    monkeypatch.setattr(worker, "process_claimed_job", finish_active_job)

    worker.run_worker(poll_seconds=1)

    assert len(claim_calls) == 1
    assert len(processed) == 1
    assert db.committed


def test_verified_snapshot_copies_and_cleans_up(monkeypatch, tmp_path):
    source = tmp_path / "source.pdf"
    content = b"verified PDF test content"
    source.write_bytes(content)
    expected_hash = worker.hashlib.sha256(content).hexdigest()

    real_temp_directory = worker.tempfile.TemporaryDirectory
    created_dirs = []

    def tracked_temp_directory(*args, **kwargs):
        context = real_temp_directory(*args, **kwargs)
        created_dirs.append(Path(context.name))
        return context

    monkeypatch.setattr(
        worker.tempfile,
        "TemporaryDirectory",
        tracked_temp_directory,
    )

    with worker._verified_snapshot(
        source,
        expected_hash,
        "original.pdf",
    ) as snapshot:
        assert snapshot.exists()
        assert snapshot.suffix == ".pdf"
        assert snapshot.read_bytes() == content
        snapshot_path = snapshot

    assert not snapshot_path.exists()
    assert len(created_dirs) == 1
    assert not created_dirs[0].exists()
    assert source.read_bytes() == content


def test_verified_snapshot_rejects_hash_mismatch_and_cleans_up(
    monkeypatch, tmp_path
):
    source = tmp_path / "source.docx"
    source.write_bytes(b"document content")

    real_temp_directory = worker.tempfile.TemporaryDirectory
    created_dirs = []

    def tracked_temp_directory(*args, **kwargs):
        context = real_temp_directory(*args, **kwargs)
        created_dirs.append(Path(context.name))
        return context

    monkeypatch.setattr(
        worker.tempfile,
        "TemporaryDirectory",
        tracked_temp_directory,
    )

    with pytest.raises(worker.DocumentProcessingError) as exc:
        with worker._verified_snapshot(
            source,
            "0" * 64,
            "original.docx",
        ):
            pytest.fail("Extraction snapshot must not be yielded on hash mismatch.")

    assert exc.value.code == "DOCUMENT_HASH_MISMATCH"
    assert len(created_dirs) == 1
    assert not created_dirs[0].exists()
    assert source.read_bytes() == b"document content"


def test_verified_snapshot_enforces_size_limit(monkeypatch, tmp_path):
    source = tmp_path / "large.pdf"
    source.write_bytes(b"12345")

    monkeypatch.setattr(worker, "MAX_DOCUMENT_SIZE_BYTES", 4)

    with pytest.raises(worker.DocumentProcessingError) as exc:
        with worker._verified_snapshot(
            source,
            worker.hashlib.sha256(b"12345").hexdigest(),
            "large.pdf",
        ):
            pytest.fail("Oversized document must not be yielded.")

    assert exc.value.code == "DOCUMENT_TOO_LARGE"


@pytest.mark.parametrize(
    ("error_code", "expected"),
    [
        ("DOCUMENT_HASH_MISMATCH", False),
        ("OCR_REQUIRED", False),
        ("NO_EXTRACTABLE_TEXT", False),
        ("PDF_INVALID", False),
        ("DOCX_UNSAFE_XML", False),
        ("DOCX_NO_EXTRACTABLE_TEXT", False),
        ("EXTRACTION_RESULT_TOO_LARGE", False),
        ("PDF_PAGE_EXTRACTION_FAILED", False),
        ("EXTRACTION_TIMEOUT", True),
        ("PDF_FILE_ACCESS_FAILED", True),
        ("DOCX_FILE_ACCESS_FAILED", True),
        ("WORKER_UNEXPECTED_ERROR", True),
    ],
)
def test_document_error_retry_classification(error_code, expected):
    assert worker.is_retryable_document_error(error_code) is expected


def test_build_chunks_rejects_pdf_requiring_ocr():
    segments = [SimpleNamespace(text="Some extracted page text")]

    with pytest.raises(worker.DocumentProcessingError) as exc:
        worker._build_chunks(
            {
                "extractor": "pdf",
                "pages_requiring_ocr": [2],
            },
            segments,
        )

    assert exc.value.code == "OCR_REQUIRED"


def test_build_chunks_rejects_empty_extraction():
    with pytest.raises(worker.DocumentProcessingError) as exc:
        worker._build_chunks(
            {"extractor": "docx"},
            [],
        )

    assert exc.value.code == "NO_EXTRACTABLE_TEXT"


def test_build_chunks_accepts_extractable_text():
    chunks = worker._build_chunks(
        {"extractor": "docx"},
        [TextSegment("Valid document text for chunking.")],
    )

    assert chunks
    assert all(chunk.content.strip() for chunk in chunks)


def test_record_failure_passes_permanent_retry_policy(monkeypatch):
    job = SimpleNamespace(status="failed")
    version = SimpleNamespace(processing_status="processing")
    db = FakeWorkerDB(version=version, job=job)
    captured = {}

    def fake_fail_job(*args, **kwargs):
        captured.update(kwargs)
        return True

    monkeypatch.setattr(worker, "create_worker_session", lambda: db)
    monkeypatch.setattr(worker, "fail_job", fake_fail_job)

    result = worker._record_failure(
        uuid4(),
        uuid4(),
        "worker-1",
        1,
        "OCR_REQUIRED",
        "OCR is required.",
    )

    assert result
    assert captured["retryable"] is False
    assert version.processing_status == "failed"
    assert db.committed
    assert db.closed



def test_pdf_too_many_pages_is_permanent():
    from app.services.document_processing.worker import is_retryable_document_error

    assert is_retryable_document_error("PDF_TOO_MANY_PAGES") is False
