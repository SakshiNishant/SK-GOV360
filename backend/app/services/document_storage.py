import hashlib
import os
import re
import stat
import uuid
import zipfile

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from pathlib import PureWindowsPath
from typing import BinaryIO

MAX_DOCUMENT_SIZE_BYTES = 25 * 1024 * 1024
MAX_DOCX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
MAX_DOCX_ENTRIES = 5000
MAX_DOCX_COMPRESSION_RATIO = 200

PDF_MIME = "application/pdf"
DOCX_MIME = (
    "application/vnd.openxmlformats-officedocument."
    "wordprocessingml.document"
)

ALLOWED_MIME_BY_EXTENSION = {
    ".pdf": PDF_MIME,
    ".docx": DOCX_MIME,
}


class DocumentStorageError(Exception):
    """Raised when document validation or storage fails."""


@dataclass(frozen=True)
class StoredDocument:
    storage_key: str
    mime_type: str
    file_size_bytes: int
    sha256: str


class LocalStorageProvider:
    """Private local filesystem storage for uploaded documents."""

    def __init__(self, root: str | Path | None = None):
        project_root = Path(__file__).resolve().parents[3]

        configured_root = (
            root
            if root is not None
            else os.environ.get("SK_GOV360_DOCUMENT_STORAGE")
        )

        if configured_root is None:
            configured_root = project_root / "uploads" / "documents"

        # Keep the configured path lexical until every existing
        # component has been checked for symlink/reparse redirection.
        configured_path = Path(configured_root).expanduser()
        self.root = Path(os.path.abspath(os.fspath(configured_path)))

        self._prepare_storage_root()

        # Canonicalize only after the complete path has passed checks.
        self.root = self.root.resolve(strict=True)

    @staticmethod
    def _reject_reparse_component(path: Path) -> None:
        try:
            metadata = path.lstat()
        except FileNotFoundError:
            return
        except OSError as exc:
            raise DocumentStorageError(
                "Unable to inspect storage root."
            ) from exc

        attributes = getattr(metadata, "st_file_attributes", 0)
        reparse_flag = getattr(
            stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400
        )

        if stat.S_ISLNK(metadata.st_mode) or (attributes & reparse_flag):
            raise DocumentStorageError(
                "Storage paths cannot contain symlinks or reparse points."
            )

    def _prepare_storage_root(self) -> None:
        # Inspect every existing ancestor, including the configured root.
        current = Path(self.root.anchor)

        for part in self.root.parts[1:]:
            current = current / part

            self._reject_reparse_component(current)

            try:
                current.mkdir()
            except FileExistsError:
                pass
            except OSError as exc:
                raise DocumentStorageError(
                    "Unable to create private storage directory."
                ) from exc

            self._reject_reparse_component(current)

            if not current.is_dir():
                raise DocumentStorageError(
                    "Storage root component is not a directory."
                )

        self._reject_reparse_component(self.root)

    def _reject_symlink_components(self, path: Path) -> None:
        try:
            relative_path = path.relative_to(self.root)
        except ValueError as exc:
            raise DocumentStorageError(
                "Storage path is outside its root."
            ) from exc

        current = self.root

        for part in relative_path.parts:
            current = current / part

            try:
                metadata = current.lstat()
            except FileNotFoundError:
                continue
            except OSError as exc:
                raise DocumentStorageError(
                    "Unable to inspect storage path."
                ) from exc

            attributes = getattr(metadata, "st_file_attributes", 0)
            reparse_flag = getattr(
                stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400
            )

            if stat.S_ISLNK(metadata.st_mode) or (attributes & reparse_flag):
                raise DocumentStorageError(
                    "Storage paths cannot contain symlinks or reparse points."
                )

    @staticmethod
    def _validate_filename(filename: str) -> tuple[str, str]:
        if not filename or not filename.strip():
            raise DocumentStorageError("Filename is required.")

        if "\x00" in filename:
            raise DocumentStorageError("Invalid filename.")

        # Treat both Windows and POSIX separators as untrusted input.
        safe_name = filename.replace("\\", "/").split("/")[-1].strip()

        if not safe_name or safe_name in {".", ".."}:
            raise DocumentStorageError("Invalid filename.")

        extension = Path(safe_name).suffix.lower()

        if extension not in ALLOWED_MIME_BY_EXTENSION:
            raise DocumentStorageError(
                "Only PDF and DOCX files are allowed."
            )

        return safe_name, extension

    @staticmethod
    def _validate_mime(extension: str, declared_mime: str | None) -> str:
        expected = ALLOWED_MIME_BY_EXTENSION[extension]
        actual = (declared_mime or "").split(";")[0].strip().lower()

        # Browsers and some clients may report a generic binary MIME.
        if actual not in {expected, "application/octet-stream"}:
            raise DocumentStorageError(
                "File MIME type does not match the allowed document type."
            )

        return expected

    @staticmethod
    def _validate_file_signature(
        file_path: Path,
        extension: str,
    ) -> None:
        with file_path.open("rb") as source:
            header = source.read(8)

        if extension == ".pdf":
            if not header.startswith(b"%PDF-"):
                raise DocumentStorageError(
                    "File content is not a valid PDF signature."
                )
            return

        if extension == ".docx":
            if not header.startswith(b"PK"):
                raise DocumentStorageError(
                    "File content is not a valid DOCX container."
                )

            try:
                with zipfile.ZipFile(file_path, "r") as archive:
                    infos = archive.infolist()

                    if len(infos) > MAX_DOCX_ENTRIES:
                        raise DocumentStorageError(
                            "DOCX archive contains too many entries."
                        )

                    names = set()
                    total_uncompressed = 0

                    for info in infos:
                        normalized_name = info.filename.replace("\\", "/")
                        parts = normalized_name.split("/")

                        if (
                            normalized_name.startswith("/")
                            or re.match(r"^[A-Za-z]:", normalized_name)
                            or ".." in parts
                            or "\x00" in normalized_name
                        ):
                            raise DocumentStorageError(
                                "DOCX archive contains an unsafe path."
                            )

                        # Reject symbolic links and encrypted entries.
                        unix_mode = (info.external_attr >> 16) & 0o170000
                        if unix_mode == 0o120000 or (info.flag_bits & 0x1):
                            raise DocumentStorageError(
                                "DOCX archive contains an unsupported entry."
                            )

                        if info.file_size < 0 or info.compress_size < 0:
                            raise DocumentStorageError(
                                "DOCX archive contains invalid size metadata."
                            )

                        total_uncompressed += info.file_size

                        if total_uncompressed > MAX_DOCX_UNCOMPRESSED_BYTES:
                            raise DocumentStorageError(
                                "DOCX expanded content exceeds the 100 MB limit."
                            )

                        if info.file_size:
                            ratio = info.file_size / max(info.compress_size, 1)
                            if ratio > MAX_DOCX_COMPRESSION_RATIO:
                                raise DocumentStorageError(
                                    "DOCX archive compression ratio is unsafe."
                                )

                        normalized_key = normalized_name.casefold()
                        if normalized_key in names:
                            raise DocumentStorageError(
                                "DOCX archive contains duplicate paths."
                            )
                        names.add(normalized_key)

                    required = {
                        "[Content_Types].xml".casefold(),
                        "word/document.xml".casefold(),
                    }

                    if not required.issubset(names):
                        raise DocumentStorageError(
                            "DOCX file is missing required document parts."
                        )

                    if archive.testzip() is not None:
                        raise DocumentStorageError(
                            "DOCX archive integrity check failed."
                        )

            except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError):
                raise DocumentStorageError(
                    "DOCX file is not a valid Office document."
                )

    def store_file(
        self,
        source: BinaryIO,
        original_filename: str,
        declared_mime: str | None,
    ) -> StoredDocument:
        safe_name, extension = self._validate_filename(original_filename)
        expected_mime = self._validate_mime(extension, declared_mime)

        # The original filename is metadata only; it never becomes a path.
        del safe_name

        now = datetime.now(timezone.utc)
        relative_directory = Path(
            "documents",
            now.strftime("%Y"),
            now.strftime("%m"),
        )

        target_directory = self.root / relative_directory

        # Create each directory level only after checking it for redirection.
        current_directory = self.root

        for part in relative_directory.parts:
            current_directory = current_directory / part
            self._reject_symlink_components(current_directory)

            try:
                current_directory.mkdir(exist_ok=True)
            except OSError as exc:
                raise DocumentStorageError(
                    "Unable to create document storage directory."
                ) from exc

            self._reject_symlink_components(current_directory)

            if not current_directory.is_dir():
                raise DocumentStorageError(
                    "Storage path component is not a directory."
                )

        generated_name = f"{uuid.uuid4().hex}{extension}"
        relative_key = relative_directory / generated_name
        final_path = self.root / relative_key
        self._reject_symlink_components(final_path)

        temporary_path = target_directory / f".{uuid.uuid4().hex}.tmp"
        digest = hashlib.sha256()
        total_size = 0

        try:
            with temporary_path.open("xb") as destination:
                while True:
                    chunk = source.read(1024 * 1024)

                    if not chunk:
                        break

                    if not isinstance(chunk, bytes):
                        raise DocumentStorageError(
                            "Uploaded file stream must contain bytes."
                        )

                    total_size += len(chunk)

                    if total_size > MAX_DOCUMENT_SIZE_BYTES:
                        raise DocumentStorageError(
                            "File exceeds the 25 MB upload limit."
                        )

                    digest.update(chunk)
                    destination.write(chunk)

                destination.flush()
                os.fsync(destination.fileno())

            if total_size == 0:
                raise DocumentStorageError("Empty files are not allowed.")

            self._validate_file_signature(temporary_path, extension)

            # Atomic move: incomplete files are never exposed under final keys.
            os.replace(temporary_path, final_path)

            return StoredDocument(
                storage_key=relative_key.as_posix(),
                mime_type=expected_mime,
                file_size_bytes=total_size,
                sha256=digest.hexdigest(),
            )

        except Exception:
            # Cleanup must not hide the original storage error.
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise

    def resolve(self, storage_key: str) -> Path:
        if not storage_key or "\x00" in storage_key:
            raise DocumentStorageError("Invalid storage key.")

        # Storage keys are canonical POSIX relative paths.
        windows_path = PureWindowsPath(storage_key)
        if (
            "\\" in storage_key
            or windows_path.is_absolute()
            or windows_path.root
            or windows_path.drive
            or storage_key.startswith("/")
        ):
            raise DocumentStorageError("Invalid storage key.")

        relative_path = Path(storage_key)

        if (
            relative_path.is_absolute()
            or relative_path.drive
            or not relative_path.parts
            or any(part in {"", ".", ".."} for part in relative_path.parts)
        ):
            raise DocumentStorageError("Invalid storage key.")

        candidate = self.root / relative_path
        self._reject_symlink_components(candidate)

        try:
            resolved = candidate.resolve(strict=True)
            resolved.relative_to(self.root)
        except (ValueError, OSError):
            raise DocumentStorageError(
                "Storage key is outside storage root or unavailable."
            )

        if not resolved.is_file():
            raise DocumentStorageError("Stored document was not found.")

        # Return the checked lexical path. unlink() then targets this entry,
        # not a symlink target resolved elsewhere.
        return candidate

    def delete(self, storage_key: str) -> None:
        path = self.resolve(storage_key)
        path.unlink()


class GoogleDriveStorageProvider:
    """
    Disabled adapter placeholder.

    This class deliberately performs no OAuth, network, or Google API calls.
    A future implementation must be explicitly configured and approved.
    """

    enabled = False

    def store_file(self, *args, **kwargs):
        raise DocumentStorageError(
            "Google Drive storage is disabled."
        )

    def resolve(self, *args, **kwargs):
        raise DocumentStorageError(
            "Google Drive storage is disabled."
        )

    def delete(self, *args, **kwargs):
        raise DocumentStorageError(
            "Google Drive storage is disabled."
        )


class DocumentStorageManager:
    """Provider selector. Local is the only active provider in Phase 2."""

    def __init__(self, provider: str = "local", local_root=None):
        if provider == "local":
            self.provider = LocalStorageProvider(local_root)
            self.provider_name = "local"
        elif provider == "google_drive":
            self.provider = GoogleDriveStorageProvider()
            self.provider_name = "google_drive"
        else:
            raise DocumentStorageError("Unsupported storage provider.")

    def store_file(self, *args, **kwargs):
        return self.provider.store_file(*args, **kwargs)

    def resolve(self, *args, **kwargs):
        return self.provider.resolve(*args, **kwargs)

    def delete(self, *args, **kwargs):
        return self.provider.delete(*args, **kwargs)
