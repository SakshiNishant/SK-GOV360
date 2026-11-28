from __future__ import annotations

import json
import logging
import multiprocessing
import tempfile
from pathlib import Path
from typing import Any, Callable

from app.services.document_processing.chunker import TextSegment


DEFAULT_EXTRACTION_TIMEOUT_SECONDS = 120
MAX_EXTRACTION_TIMEOUT_SECONDS = 3600
PROCESS_JOIN_TIMEOUT_SECONDS = 5
MAX_EXTRACTION_RESULT_BYTES = 100 * 1024 * 1024


class ExtractionProcessError(Exception):
    """Safe, machine-readable subprocess extraction error."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class _ExtractionResultTooLarge(Exception):
    """Internal signal that a child result exceeded the IPC size limit."""


def _write_child_result(result_path: str, payload: dict[str, Any]) -> None:
    """Write JSON incrementally while enforcing the IPC size limit."""
    encoder = json.JSONEncoder(ensure_ascii=False, allow_nan=False)
    result_file = Path(result_path)
    total_bytes = 0

    try:
        with result_file.open("wb") as output:
            for fragment in encoder.iterencode(payload):
                encoded = fragment.encode("utf-8")
                total_bytes += len(encoded)

                if total_bytes > MAX_EXTRACTION_RESULT_BYTES:
                    raise _ExtractionResultTooLarge

                output.write(encoded)

    except _ExtractionResultTooLarge:
        try:
            result_file.unlink(missing_ok=True)
        except OSError:
            pass
        raise


logger = logging.getLogger(__name__)


def _child_extract(result_path: str, file_path: str, extension: str) -> None:
    """Run document extraction inside an isolated child process."""
    try:
        if extension == ".pdf":
            from app.services.document_processing.pdf_extractor import (
                extract_pdf_text,
            )

            try:
                result = extract_pdf_text(file_path)
            except Exception as exc:
                # Preserve the parser's safe machine-readable classification.
                # Translate parser errors to the subprocess error contract.
                from app.services.document_processing.pdf_extractor import (
                    PDFExtractionError,
                )

                if isinstance(exc, PDFExtractionError):
                    raise ExtractionProcessError(
                        exc.code,
                        str(exc),
                    ) from exc
                raise
            segments = [
                (page.text, page.page_number)
                for page in result.pages
            ]
            metadata = {
                "extractor": "pdf",
                "page_count": result.page_count,
                "pages_requiring_ocr": list(result.pages_requiring_ocr),
            }

        elif extension == ".docx":
            from app.services.document_processing.docx_extractor import (
                extract_docx_text,
            )

            try:
                result = extract_docx_text(file_path)
            except Exception as exc:
                # Preserve DOCX parser codes for worker error classification.
                from app.services.document_processing.docx_extractor import (
                    DOCXExtractionError,
                )

                if isinstance(exc, DOCXExtractionError):
                    raise ExtractionProcessError(
                        exc.code,
                        str(exc),
                    ) from exc
                raise

            if result.is_empty:
                raise ExtractionProcessError(
                    "DOCX_NO_EXTRACTABLE_TEXT",
                    "The DOCX document contains no extractable text.",
                )

            segments = [
                (block.text, None)
                for block in result.blocks
                if block.text.strip()
            ]
            metadata = {
                "extractor": "docx",
                "paragraph_count": result.paragraph_count,
                "table_count": result.table_count,
            }

        else:
            raise ExtractionProcessError(
                "UNSUPPORTED_DOCUMENT_TYPE",
                "This document type is not supported for extraction.",
            )

        _write_child_result(result_path, {
            "ok": True,
            "segments": segments,
            "metadata": metadata,
        })

    except _ExtractionResultTooLarge:
        try:
            _write_child_result(result_path, {
                "ok": False,
                "code": "EXTRACTION_RESULT_TOO_LARGE",
                "message": "The extraction result exceeded the permitted size.",
            })
        except Exception:
            pass

    except ExtractionProcessError as exc:
        _write_child_result(result_path, {
            "ok": False,
            "code": exc.code,
            "message": str(exc),
        })

    except Exception:
        # Do not expose tracebacks or sensitive document contents.
        try:
            _write_child_result(result_path, {
                "ok": False,
                "code": "EXTRACTION_CHILD_ERROR",
                "message": "Document extraction failed in the child process.",
            })
        except Exception:
            pass


def _stop_child(process) -> None:
    """Stop a child with bounded waits and report an unreaped process."""
    if process.is_alive():
        process.terminate()
        process.join(timeout=PROCESS_JOIN_TIMEOUT_SECONDS)

    if process.is_alive():
        process.kill()
        process.join(timeout=PROCESS_JOIN_TIMEOUT_SECONDS)

    if process.is_alive():
        raise ExtractionProcessError(
            "EXTRACTION_PROCESS_STOP_FAILED",
            "The extraction process could not be stopped within the permitted time.",
        )


def _run_child_process(
    target: Callable,
    args: tuple,
    *,
    timeout_seconds: int,
) -> dict[str, Any]:
    """Run extraction with a process-level deadline and file-based IPC."""
    if (
        isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, int)
        or not 1 <= timeout_seconds <= MAX_EXTRACTION_TIMEOUT_SECONDS
    ):
        raise ValueError("timeout_seconds must be between 1 and 3600.")

    context = multiprocessing.get_context("spawn")
    started = False
    process = None
    preserve_temp_dir = False
    temp_dir = tempfile.TemporaryDirectory(
        prefix="sk-gov360-extraction-"
    )

    try:
        result_path = str(Path(temp_dir.name) / "result.json")

        process = context.Process(
            target=target,
            args=(result_path, *args),
            name="sk-gov360-document-extraction",
            daemon=False,
        )

        try:
            process.start()
            started = True
        except Exception as exc:
            raise ExtractionProcessError(
                "EXTRACTION_PROCESS_START_FAILED",
                "The extraction process could not be started.",
            ) from exc

        process.join(timeout=timeout_seconds)

        if process.is_alive():
            try:
                _stop_child(process)
            except ExtractionProcessError:
                # Keep the IPC directory while the OS process may still
                # reference it. Leaking this private temp directory is
                # safer than deleting files beneath a live child.
                preserve_temp_dir = True
                raise

            raise ExtractionProcessError(
                "EXTRACTION_TIMEOUT",
                "Document extraction exceeded the permitted time limit.",
            )

        if process.exitcode != 0:
            raise ExtractionProcessError(
                "EXTRACTION_CHILD_EXITED",
                "The extraction process exited without a valid result.",
            )

        result_file = Path(result_path)

        if not result_file.is_file():
            raise ExtractionProcessError(
                "EXTRACTION_CHILD_EXITED",
                "The extraction process did not produce a result.",
            )

        try:
            result_size = result_file.stat().st_size
        except OSError as exc:
            raise ExtractionProcessError(
                "EXTRACTION_INVALID_RESPONSE",
                "The extraction process returned an unreadable result.",
            ) from exc

        if result_size > MAX_EXTRACTION_RESULT_BYTES:
            raise ExtractionProcessError(
                "EXTRACTION_RESULT_TOO_LARGE",
                "The extraction process result exceeded the permitted size.",
            )

        try:
            payload = json.loads(result_file.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ExtractionProcessError(
                "EXTRACTION_INVALID_RESPONSE",
                "The extraction process returned an invalid response.",
            ) from exc

        if (
            not isinstance(payload, dict)
            or not isinstance(payload.get("ok"), bool)
        ):
            raise ExtractionProcessError(
                "EXTRACTION_INVALID_RESPONSE",
                "The extraction process returned an invalid response.",
            )

        return payload

    finally:
        if started and process is not None:
            if process.is_alive() and not preserve_temp_dir:
                try:
                    _stop_child(process)
                except ExtractionProcessError:
                    preserve_temp_dir = True
                    raise

            # multiprocessing.Process.close() is invalid while the
            # underlying child is still alive.
            if not process.is_alive():
                process.close()

        if preserve_temp_dir:
            # Detach automatic cleanup so a still-running child cannot
            # lose its IPC directory underneath it.
            temp_dir._finalizer.detach()
        else:
            try:
                temp_dir.cleanup()
            except OSError:
                # Cleanup failure must not replace the extraction result/error.
                logger.warning(
                    "Could not clean extraction temporary directory.",
                    exc_info=True,
                )


def extract_in_subprocess(
    file_path: str | Path,
    original_filename: str,
    *,
    timeout_seconds: int = DEFAULT_EXTRACTION_TIMEOUT_SECONDS,
) -> tuple[list[TextSegment], dict[str, Any]]:
    """Extract PDF/DOCX text in a separate process.

    This function does not create database sessions or access the database.
    """
    extension = Path(original_filename).suffix.lower()

    if extension not in {".pdf", ".docx"}:
        raise ExtractionProcessError(
            "UNSUPPORTED_DOCUMENT_TYPE",
            "This document type is not supported for extraction.",
        )

    payload = _run_child_process(
        _child_extract,
        (str(Path(file_path)), extension),
        timeout_seconds=timeout_seconds,
    )

    if not payload["ok"]:
        raise ExtractionProcessError(
            str(payload.get("code", "EXTRACTION_CHILD_ERROR")),
            str(payload.get("message", "Document extraction failed.")),
        )

    try:
        raw_segments = payload["segments"]
        metadata = payload["metadata"]

        if not isinstance(raw_segments, list):
            raise ValueError("segments must be a list.")

        if not isinstance(metadata, dict):
            raise ValueError("metadata must be an object.")

        extractor = metadata.get("extractor")
        if not isinstance(extractor, str) or extractor not in {"pdf", "docx"}:
            raise ValueError("Invalid extractor metadata.")

        segments = []
        for item in raw_segments:
            if not isinstance(item, list) or len(item) != 2:
                raise ValueError("Each segment must contain exactly two values.")

            text, page_number = item

            if not isinstance(text, str):
                raise ValueError("Segment text must be a string.")

            if page_number is not None and (
                isinstance(page_number, bool)
                or not isinstance(page_number, int)
                or page_number < 1
            ):
                raise ValueError("Invalid segment page number.")

            segments.append(
                TextSegment(text=text, page_number=page_number)
            )

        if extractor == "pdf":
            page_count = metadata.get("page_count")
            ocr_pages = metadata.get("pages_requiring_ocr")

            if (
                isinstance(page_count, bool)
                or not isinstance(page_count, int)
                or page_count < 1
            ):
                raise ValueError("Invalid PDF page count.")

            if not isinstance(ocr_pages, list):
                raise ValueError("Invalid PDF OCR page list.")

            for page in ocr_pages:
                if (
                    isinstance(page, bool)
                    or not isinstance(page, int)
                    or page < 1
                    or page > page_count
                ):
                    raise ValueError("Invalid PDF OCR page number.")

            for segment in segments:
                if (
                    segment.page_number is None
                    or segment.page_number > page_count
                ):
                    raise ValueError("PDF segment page number is out of range.")

        elif extractor == "docx":
            for field in ("paragraph_count", "table_count"):
                value = metadata.get(field)
                if (
                    isinstance(value, bool)
                    or not isinstance(value, int)
                    or value < 0
                ):
                    raise ValueError("Invalid DOCX metadata.")

    except (KeyError, TypeError, ValueError) as exc:
        raise ExtractionProcessError(
            "EXTRACTION_INVALID_RESPONSE",
            "The extraction process returned malformed data.",
        ) from exc

    return segments, metadata
