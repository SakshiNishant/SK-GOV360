import json
import os
import time

import pytest
from pathlib import Path
from docx import Document
from pypdf import PdfWriter

from app.services.document_processing.extraction_subprocess import (
    ExtractionProcessError,
    _run_child_process,
    extract_in_subprocess,
)


def _slow_child(result_path):
    time.sleep(10)
    Path(result_path).write_text(
        json.dumps({"ok": True}),
        encoding="utf-8",
    )


def _crash_child(result_path):
    os._exit(17)


def _malformed_child(result_path):
    Path(result_path).write_text("{", encoding="utf-8")


def test_result_writer_enforces_size_limit_and_removes_partial_file(
    monkeypatch, tmp_path
):
    from app.services.document_processing import extraction_subprocess

    monkeypatch.setattr(
        extraction_subprocess,
        "MAX_EXTRACTION_RESULT_BYTES",
        16,
    )

    result_path = tmp_path / "result.json"

    with pytest.raises(extraction_subprocess._ExtractionResultTooLarge):
        extraction_subprocess._write_child_result(
            str(result_path),
            {"ok": True, "data": "x" * 100},
        )

    assert not result_path.exists()


def test_result_writer_accepts_result_within_size_limit(monkeypatch, tmp_path):
    from app.services.document_processing import extraction_subprocess

    monkeypatch.setattr(
        extraction_subprocess,
        "MAX_EXTRACTION_RESULT_BYTES",
        100,
    )

    result_path = tmp_path / "result.json"
    payload = {"ok": True, "message": "small"}

    extraction_subprocess._write_child_result(str(result_path), payload)

    assert json.loads(result_path.read_text(encoding="utf-8")) == payload
    assert result_path.stat().st_size <= 100


def test_extract_docx_in_separate_process(tmp_path):
    path = tmp_path / "sample.docx"

    document = Document()
    document.add_paragraph("Nashik governance document")
    document.save(path)

    segments, metadata = extract_in_subprocess(
        path,
        "sample.docx",
        timeout_seconds=30,
    )

    assert any(
        "Nashik governance document" in segment.text
        for segment in segments
    )
    assert metadata["extractor"] == "docx"
    assert metadata["paragraph_count"] >= 1


def test_extract_pdf_in_separate_process(tmp_path):
    path = tmp_path / "sample.pdf"

    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)

    with path.open("wb") as output:
        writer.write(output)

    segments, metadata = extract_in_subprocess(
        path,
        "sample.pdf",
        timeout_seconds=30,
    )

    assert len(segments) == 1
    assert segments[0].page_number == 1
    assert metadata["extractor"] == "pdf"
    assert metadata["page_count"] == 1


def test_rejects_unsupported_extension_without_starting_process(tmp_path):
    with pytest.raises(ExtractionProcessError) as error:
        extract_in_subprocess(
            tmp_path / "sample.txt",
            "sample.txt",
        )

    assert error.value.code == "UNSUPPORTED_DOCUMENT_TYPE"


@pytest.mark.parametrize("timeout", [0, -1, 3601, True, 1.5])
def test_rejects_invalid_timeout(timeout):
    with pytest.raises(ValueError):
        _run_child_process(
            _slow_child,
            (),
            timeout_seconds=timeout,
        )


def test_terminates_child_when_timeout_is_exceeded():
    with pytest.raises(ExtractionProcessError) as error:
        _run_child_process(
            _slow_child,
            (),
            timeout_seconds=1,
        )

    assert error.value.code == "EXTRACTION_TIMEOUT"


def test_cleanup_oserror_does_not_mask_child_error(monkeypatch):
    from app.services.document_processing import extraction_subprocess

    real_temporary_directory = extraction_subprocess.tempfile.TemporaryDirectory

    class CleanupFailureWrapper:
        def __init__(self, *args, **kwargs):
            self._inner = real_temporary_directory(*args, **kwargs)
            self.name = self._inner.name
            self._finalizer = self._inner._finalizer

        def cleanup(self):
            self._inner.cleanup()
            raise OSError("simulated cleanup failure")

    monkeypatch.setattr(
        extraction_subprocess.tempfile,
        "TemporaryDirectory",
        CleanupFailureWrapper,
    )

    with pytest.raises(ExtractionProcessError) as error:
        _run_child_process(
            _crash_child,
            (),
            timeout_seconds=10,
        )

    assert error.value.code == "EXTRACTION_CHILD_EXITED"


def test_reports_child_crash_without_result():
    with pytest.raises(ExtractionProcessError) as error:
        _run_child_process(
            _crash_child,
            (),
            timeout_seconds=10,
        )

    assert error.value.code == "EXTRACTION_CHILD_EXITED"


def test_rejects_malformed_child_result():
    with pytest.raises(ExtractionProcessError) as error:
        _run_child_process(
            _malformed_child,
            (),
            timeout_seconds=10,
        )

    assert error.value.code == "EXTRACTION_INVALID_RESPONSE"

class FakeChildProcess:
    def __init__(self):
        self.alive = True
        self.terminated = False
        self.killed = False
        self.join_calls = []

    def is_alive(self):
        return self.alive

    def terminate(self):
        self.terminated = True

    def kill(self):
        self.killed = True
        self.alive = False

    def join(self, timeout=None):
        self.join_calls.append(timeout)


def test_stop_child_escalates_to_kill_and_waits_for_exit():
    from app.services.document_processing import extraction_subprocess

    process = FakeChildProcess()

    extraction_subprocess._stop_child(process)

    assert process.terminated
    assert process.killed
    assert not process.is_alive()
    assert process.join_calls == [
        extraction_subprocess.PROCESS_JOIN_TIMEOUT_SECONDS,
        extraction_subprocess.PROCESS_JOIN_TIMEOUT_SECONDS,
    ]

class UnstoppableFakeChildProcess(FakeChildProcess):
    def kill(self):
        self.killed = True
        # Simulate an OS process that did not exit after kill.


def test_stop_child_raises_if_process_survives_kill():
    from app.services.document_processing import extraction_subprocess

    process = UnstoppableFakeChildProcess()

    with pytest.raises(
        ExtractionProcessError,
        match="could not be stopped",
    ):
        extraction_subprocess._stop_child(process)

    assert process.terminated
    assert process.killed
    assert process.is_alive()



def test_stop_child_uses_bounded_wait_after_kill():
    from app.services.document_processing import extraction_subprocess

    process = UnstoppableFakeChildProcess()

    with pytest.raises(ExtractionProcessError):
        extraction_subprocess._stop_child(process)

    assert process.join_calls == [
        extraction_subprocess.PROCESS_JOIN_TIMEOUT_SECONDS,
        extraction_subprocess.PROCESS_JOIN_TIMEOUT_SECONDS,
    ]

# EDGE_CASE_HARDENING_TESTS_V1

@pytest.mark.parametrize(
    "payload",
    [
        {"ok": True, "segments": [["text", True]], "metadata": {}},
        {"ok": True, "segments": [["text", 1.5]], "metadata": {}},
        {"ok": True, "segments": [["text", "1"]], "metadata": {}},
        {"ok": True, "segments": [["text", 0]], "metadata": {}},
        {"ok": True, "segments": [["text", -1]], "metadata": {}},
        {"ok": True, "segments": [["text", None, "extra"]], "metadata": {}},
        {"ok": True, "segments": [["text"]], "metadata": {}},
        {"ok": True, "segments": [["text", None]], "metadata": []},
        {"ok": True, "segments": "not-a-list", "metadata": {}},
    ],
)
def test_rejects_malformed_extraction_payload(monkeypatch, tmp_path, payload):
    from app.services.document_processing import extraction_subprocess

    monkeypatch.setattr(
        extraction_subprocess,
        "_run_child_process",
        lambda *args, **kwargs: payload,
    )

    with pytest.raises(ExtractionProcessError) as error:
        extract_in_subprocess(tmp_path / "sample.pdf", "sample.pdf")

    assert error.value.code == "EXTRACTION_INVALID_RESPONSE"


def test_rejects_non_string_segment_text_in_child_payload(monkeypatch, tmp_path):
    from app.services.document_processing import extraction_subprocess

    monkeypatch.setattr(
        extraction_subprocess,
        "_run_child_process",
        lambda *args, **kwargs: {
            "ok": True,
            "segments": [[123, None]],
            "metadata": {"extractor": "docx"},
        },
    )

    with pytest.raises(ExtractionProcessError) as error:
        extract_in_subprocess(tmp_path / "sample.docx", "sample.docx")

    assert error.value.code == "EXTRACTION_INVALID_RESPONSE"


def test_rejects_invalid_metadata_values(monkeypatch, tmp_path):
    from app.services.document_processing import extraction_subprocess

    monkeypatch.setattr(
        extraction_subprocess,
        "_run_child_process",
        lambda *args, **kwargs: {
            "ok": True,
            "segments": [["valid text", None]],
            "metadata": {"extractor": 123},
        },
    )

    with pytest.raises(ExtractionProcessError) as error:
        extract_in_subprocess(tmp_path / "sample.docx", "sample.docx")

    assert error.value.code == "EXTRACTION_INVALID_RESPONSE"


def _oversized_result_child(result_path):
    from pathlib import Path
    Path(result_path).write_text('{"ok":true}' * 20, encoding="utf-8")


def test_rejects_oversized_child_result(monkeypatch):
    from app.services.document_processing import extraction_subprocess

    monkeypatch.setattr(
        extraction_subprocess,
        "MAX_EXTRACTION_RESULT_BYTES",
        32,
        raising=False,
    )

    with pytest.raises(ExtractionProcessError) as error:
        _run_child_process(
            _oversized_result_child,
            (),
            timeout_seconds=10,
        )

    assert error.value.code == "EXTRACTION_RESULT_TOO_LARGE"



@pytest.mark.parametrize("page_number", [None, 3])
def test_rejects_pdf_segment_page_outside_document_range(
    monkeypatch, tmp_path, page_number
):
    from app.services.document_processing import extraction_subprocess

    monkeypatch.setattr(
        extraction_subprocess,
        "_run_child_process",
        lambda *args, **kwargs: {
            "ok": True,
            "segments": [["text", page_number]],
            "metadata": {
                "extractor": "pdf",
                "page_count": 2,
                "pages_requiring_ocr": [],
            },
        },
    )

    with pytest.raises(ExtractionProcessError) as error:
        extract_in_subprocess(tmp_path / "sample.pdf", "sample.pdf")

    assert error.value.code == "EXTRACTION_INVALID_RESPONSE"

@pytest.mark.parametrize(
    ("filename", "content", "expected_code"),
    [
        (
            "malformed.pdf",
            b"%PDF-1.7\\nnot a valid PDF object structure",
            "PDF_INVALID",
        ),
        (
            "invalid.docx",
            b"not a DOCX archive",
            "DOCX_INVALID",
        ),
    ],
)
def test_preserves_parser_error_code_from_child_process(
    tmp_path, filename, content, expected_code
):
    path = tmp_path / filename
    path.write_bytes(content)

    with pytest.raises(ExtractionProcessError) as error:
        extract_in_subprocess(path, filename, timeout_seconds=30)

    assert error.value.code == expected_code
    assert error.value.code != "EXTRACTION_CHILD_ERROR"
