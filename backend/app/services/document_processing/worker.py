from __future__ import annotations

import argparse
import hashlib
import hmac
import logging
import os
import signal
import socket
import stat
import tempfile
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import delete, select, update

from app.db.session import create_worker_session
from app.models import (
    DocumentChunk,
    DocumentProcessingJob,
    DocumentVersion,
)
from app.services.document_storage import (
    MAX_DOCUMENT_SIZE_BYTES,
    DocumentStorageManager,
)
from app.services.document_processing.chunker import (
    chunk_text_segments,
)
from app.services.document_processing.extraction_subprocess import (
    ExtractionProcessError,
    extract_in_subprocess,
)
from app.services.document_processing.job_service import (
    claim_next_job,
    complete_job,
    fail_job,
    heartbeat_job,
    recover_stale_jobs,
)


logger = logging.getLogger("sk_gov360.document_worker")

LEASE_SECONDS = 300
HEARTBEAT_SECONDS = 60
DEFAULT_POLL_SECONDS = 5


class LeaseLostError(Exception):
    """Raised when this worker no longer owns the job lease."""


class DocumentProcessingError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@contextmanager
def _verified_snapshot(
    file_path: Path,
    expected_hash: str,
    original_filename: str,
):
    suffix = Path(original_filename).suffix.lower()
    if suffix not in {".pdf", ".docx"}:
        suffix = ".unsupported"

    with tempfile.TemporaryDirectory(prefix="sk-gov360-doc-") as temp_dir:
        snapshot_path = Path(temp_dir) / f"verified-document{suffix}"
        digest = hashlib.sha256()
        total_size = 0

        try:
            with file_path.open("rb") as source:
                file_info = os.fstat(source.fileno())

                if not stat.S_ISREG(file_info.st_mode):
                    raise DocumentProcessingError(
                        "DOCUMENT_FILE_INVALID",
                        "Stored document is not a regular file.",
                    )

                if file_info.st_size > MAX_DOCUMENT_SIZE_BYTES:
                    raise DocumentProcessingError(
                        "DOCUMENT_TOO_LARGE",
                        "Stored document exceeds the permitted size.",
                    )

                with snapshot_path.open("xb") as destination:
                    while True:
                        block = source.read(1024 * 1024)
                        if not block:
                            break

                        total_size += len(block)
                        if total_size > MAX_DOCUMENT_SIZE_BYTES:
                            raise DocumentProcessingError(
                                "DOCUMENT_TOO_LARGE",
                                "Stored document exceeds the permitted size.",
                            )

                        digest.update(block)
                        destination.write(block)

        except DocumentProcessingError:
            raise
        except OSError as exc:
            raise DocumentProcessingError(
                "DOCUMENT_FILE_ACCESS_FAILED",
                "Stored document could not be copied for verification.",
            ) from exc

        actual_hash = digest.hexdigest()
        if (
            not isinstance(expected_hash, str)
            or not hmac.compare_digest(actual_hash, expected_hash)
        ):
            raise DocumentProcessingError(
                "DOCUMENT_HASH_MISMATCH",
                "Stored document integrity verification failed.",
            )

        yield snapshot_path


PERMANENT_DOCUMENT_ERRORS = frozenset({
    "DOCUMENT_VERSION_NOT_FOUND",
    "DOCUMENT_FILE_INVALID",
    "DOCUMENT_TOO_LARGE",
    "DOCUMENT_HASH_MISMATCH",
    "UNSUPPORTED_DOCUMENT_TYPE",
    "OCR_REQUIRED",
    "NO_EXTRACTABLE_TEXT",
    "PDF_INVALID_FILE",
    "PDF_EMPTY",
    "PDF_TOO_LARGE",
    "PDF_INVALID",
    "PDF_ENCRYPTED",
    "PDF_NO_PAGES",
    "PDF_TOO_MANY_PAGES",
    "PDF_PAGE_TEXT_TOO_LARGE",
    "PDF_TEXT_TOO_LARGE",
    "DOCX_TOO_MANY_BLOCKS",
    "DOCX_TEXT_TOO_LARGE",
    "DOCX_TOO_MANY_CELLS",
    "DOCX_XML_PART_TOO_LARGE",
    "DOCX_UNSAFE_XML",
    "DOCX_INVALID_CONTAINER",
    "DOCX_XML_TOTAL_TOO_LARGE",
    "DOCX_XML_TOO_DEEP",
    "DOCX_TOO_MANY_ENTRIES",
    "DOCX_UNSAFE_PATH",
    "DOCX_DUPLICATE_ENTRY",
    "DOCX_UNSUPPORTED_ENTRY",
    "DOCX_EXPANSION_TOO_LARGE",
    "DOCX_COMPRESSION_RATIO_TOO_HIGH",
    "DOCX_TABLE_TOO_DEEP",
    "DOCX_INVALID_FILE",
    "DOCX_EMPTY",
    "DOCX_TOO_LARGE",
    "DOCX_INVALID",
    "DOCX_FILE_CHANGED",
    "DOCX_PARSE_FAILED",
    "DOCX_NO_EXTRACTABLE_TEXT",
    "EXTRACTION_RESULT_TOO_LARGE",
    "PDF_PAGE_EXTRACTION_FAILED",
    "PDF_NOT_FOUND",
    "DOCX_NOT_FOUND",
})


def is_retryable_document_error(error_code: str) -> bool:
    return error_code not in PERMANENT_DOCUMENT_ERRORS


def _heartbeat_loop(
    job_id,
    worker_id: str,
    lease_generation: int,
    stop_event: threading.Event,
    lost_event: threading.Event,
) -> None:
    while not stop_event.wait(HEARTBEAT_SECONDS):
        db = create_worker_session()

        try:
            renewed = heartbeat_job(
                db,
                job_id,
                worker_id,
                lease_generation,
                lease_seconds=LEASE_SECONDS,
            )

            if not renewed:
                db.rollback()
                lost_event.set()
                logger.warning("Worker lease lost for job %s", job_id)
                return

            db.commit()

        except Exception:
            db.rollback()
            lost_event.set()
            logger.exception("Heartbeat failed for job %s", job_id)
            return

        finally:
            db.close()


def _extract_segments(version: DocumentVersion, file_path: Path):
    try:
        return extract_in_subprocess(
            file_path,
            version.original_filename,
        )
    except ExtractionProcessError as exc:
        raise DocumentProcessingError(
            exc.code,
            str(exc),
        ) from exc


def _persist_result(
    job_id,
    version_id,
    worker_id: str,
    lease_generation: int,
    chunks,
    metadata: dict,
) -> bool:
    db = create_worker_session()

    try:
        # Validate and release the lease first. The transaction remains
        # open, so any later failure rolls this update back.
        completed = complete_job(
            db,
            job_id,
            worker_id,
            lease_generation,
        )

        if not completed:
            db.rollback()
            return False

        version = db.scalar(
            select(DocumentVersion)
            .where(DocumentVersion.id == version_id)
            .with_for_update()
        )

        if version is None:
            db.rollback()
            raise DocumentProcessingError(
                "DOCUMENT_VERSION_NOT_FOUND",
                "The document version no longer exists.",
            )

        # Replace chunks and mark the version complete in one transaction.
        db.execute(
            delete(DocumentChunk).where(
                DocumentChunk.document_version_id == version_id
            )
        )

        for chunk in chunks:
            db.add(
                DocumentChunk(
                    document_version_id=version_id,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    content_hash=chunk.content_hash,
                    page_start=chunk.page_start,
                    page_end=chunk.page_end,
                    token_count=chunk.token_count,
                    chunk_metadata={
                        "token_count_method": "whitespace_word_count",
                    },
                )
            )

        version.processing_status = "completed"

        job_metadata = {
            **metadata,
            "chunk_count": len(chunks),
            "content_hash_verified": True,
            "token_count_method": "whitespace_word_count",
        }

        db.execute(
            update(DocumentProcessingJob)
            .where(DocumentProcessingJob.id == job_id)
            .values(processing_metadata=job_metadata)
        )

        db.flush()

        db.commit()
        return True

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def _build_chunks(metadata: dict, segments):
    if (
        metadata.get("extractor") == "pdf"
        and metadata.get("pages_requiring_ocr")
    ):
        raise DocumentProcessingError(
            "OCR_REQUIRED",
            "The PDF contains pages requiring OCR; OCR processing is not enabled.",
        )

    chunks = chunk_text_segments(segments)

    if not chunks:
        raise DocumentProcessingError(
            "NO_EXTRACTABLE_TEXT",
            "The document contains no extractable text.",
        )

    return chunks


def _record_failure(
    job_id,
    version_id,
    worker_id: str,
    lease_generation: int,
    error_code: str,
    error_message: str,
) -> bool:
    db = create_worker_session()

    try:
        recorded = fail_job(
            db,
            job_id,
            worker_id,
            lease_generation,
            error_code=error_code,
            error_message=error_message,
            retryable=is_retryable_document_error(error_code),
        )

        if not recorded:
            db.rollback()
            return False

        job = db.get(DocumentProcessingJob, job_id)
        version = db.get(DocumentVersion, version_id)

        if version is not None and job is not None:
            version.processing_status = (
                "pending" if job.status == "queued" else "failed"
            )

        db.commit()
        return True

    except Exception:
        db.rollback()
        logger.exception("Could not record failure for job %s", job_id)
        return False

    finally:
        db.close()


def process_claimed_job(
    job_id,
    version_id,
    worker_id: str,
    lease_generation: int,
) -> bool:
    stop_event = threading.Event()
    lost_event = threading.Event()

    heartbeat_thread = threading.Thread(
        target=_heartbeat_loop,
        args=(
            job_id,
            worker_id,
            lease_generation,
            stop_event,
            lost_event,
        ),
        name=f"document-heartbeat-{str(job_id)[:8]}",
        daemon=True,
    )
    heartbeat_thread.start()

    try:
        db = create_worker_session()

        try:
            version = db.get(DocumentVersion, version_id)

            if version is None:
                raise DocumentProcessingError(
                    "DOCUMENT_VERSION_NOT_FOUND",
                    "The document version no longer exists.",
                )

            # Copy values before closing the session.
            storage_key = version.storage_key
            expected_hash = version.sha256
            original_filename = version.original_filename

        finally:
            db.close()

        storage = DocumentStorageManager(provider="local")
        file_path = storage.resolve(storage_key)

        # Use a detached value object for extraction.
        class VersionInfo:
            pass

        version_info = VersionInfo()
        version_info.original_filename = original_filename

        with _verified_snapshot(
            file_path,
            expected_hash,
            original_filename,
        ) as snapshot_path:
            # Extraction reads only the exact bytes whose hash was verified.
            segments, metadata = _extract_segments(
                version_info,
                snapshot_path,
            )

            if lost_event.is_set():
                raise LeaseLostError(
                    "Worker lease was lost during extraction."
                )

            chunks = _build_chunks(metadata, segments)

        # Stop heartbeat before the final transaction locks the job row.
        stop_event.set()
        heartbeat_thread.join(timeout=5)

        if heartbeat_thread.is_alive():
            raise LeaseLostError("Heartbeat thread did not stop cleanly.")

        if lost_event.is_set():
            raise LeaseLostError("Worker lease was lost before persistence.")

        completed = _persist_result(
            job_id,
            version_id,
            worker_id,
            lease_generation,
            chunks,
            metadata,
        )

        if not completed:
            logger.warning(
                "Discarded stale worker result for job %s",
                job_id,
            )
            return False

        logger.info(
            "Completed document job %s with %s chunks",
            job_id,
            len(chunks),
        )
        return True

    except LeaseLostError:
        logger.warning("Job %s is no longer owned by this worker", job_id)
        return False

    except DocumentProcessingError as exc:
        _record_failure(
            job_id,
            version_id,
            worker_id,
            lease_generation,
            exc.code,
            str(exc),
        )
        logger.warning("Document processing failed for job %s: %s", job_id, exc.code)
        return False

    except Exception:
        logger.exception("Unexpected processing error for job %s", job_id)
        _record_failure(
            job_id,
            version_id,
            worker_id,
            lease_generation,
            "WORKER_UNEXPECTED_ERROR",
            "An unexpected document processing error occurred.",
        )
        return False

    finally:
        stop_event.set()
        heartbeat_thread.join(timeout=5)


def run_worker(
    *,
    poll_seconds: int = DEFAULT_POLL_SECONDS,
    run_once: bool = False,
) -> None:
    if poll_seconds < 1 or poll_seconds > 300:
        raise ValueError("poll_seconds must be between 1 and 300.")

    worker_id = (
        f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"
    )[:100]

    shutdown_event = threading.Event()

    def request_shutdown(signum, frame):
        logger.info("Shutdown signal received.")
        shutdown_event.set()

    signal.signal(signal.SIGINT, request_shutdown)
    signal.signal(signal.SIGTERM, request_shutdown)

    logger.info("Document worker started: %s", worker_id)

    while not shutdown_event.is_set():
        job_data = None

        db = create_worker_session()

        try:
            recovered = recover_stale_jobs(db)
            db.commit()

            if recovered:
                logger.warning("Recovered %s stale document jobs", recovered)

            job = claim_next_job(
                db,
                worker_id,
                lease_seconds=LEASE_SECONDS,
            )

            if shutdown_event.is_set():
                # Shutdown arrived during claim; do not accept this job.
                db.rollback()

            elif job is not None:
                job_data = (
                    job.id,
                    job.document_version_id,
                    job.lease_generation,
                )
                db.commit()

        except Exception:
            db.rollback()
            logger.exception("Worker queue polling failed.")

        finally:
            db.close()

        if job_data is not None:
            job_id, version_id, generation = job_data

            process_claimed_job(
                job_id,
                version_id,
                worker_id,
                generation,
            )

            if run_once:
                break

        elif run_once:
            break

        else:
            shutdown_event.wait(poll_seconds)

    logger.info("Document worker stopped: %s", worker_id)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="SK-GOV360 document processing worker"
    )
    parser.add_argument(
        "--poll-seconds",
        type=int,
        default=DEFAULT_POLL_SECONDS,
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Process at most one available job and exit.",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    run_worker(
        poll_seconds=args.poll_seconds,
        run_once=args.once,
    )


if __name__ == "__main__":
    main()
