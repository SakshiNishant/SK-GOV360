from dataclasses import dataclass
from pathlib import Path

import os
import stat

from pypdf import PdfReader
from app.services.document_processing.errors import DocumentExtractionError
from app.services.document_storage import MAX_DOCUMENT_SIZE_BYTES


MAX_PDF_SIZE_BYTES = MAX_DOCUMENT_SIZE_BYTES
MAX_PDF_PAGES = 500
MAX_PDF_PAGE_TEXT_CHARS = 250_000
MAX_PDF_TOTAL_TEXT_CHARS = 5_000_000


class PDFExtractionError(DocumentExtractionError):
    def __init__(self, code: str, message: str, page_number: int | None = None):
        super().__init__(message)
        self.code = code
        self.page_number = page_number


@dataclass(frozen=True)
class PDFPageText:
    page_number: int
    text: str


@dataclass(frozen=True)
class PDFExtractionResult:
    page_count: int
    pages: tuple[PDFPageText, ...]
    pages_requiring_ocr: tuple[int, ...]

    @property
    def requires_ocr(self) -> bool:
        return bool(self.pages_requiring_ocr)


def extract_pdf_text(file_path: str | Path) -> PDFExtractionResult:
    path = Path(file_path)

    try:
        with path.open("rb") as source:
            file_info = os.fstat(source.fileno())

            if not stat.S_ISREG(file_info.st_mode):
                raise PDFExtractionError("PDF_INVALID_FILE", "The supplied PDF path is not a regular file.")

            if file_info.st_size <= 0:
                raise PDFExtractionError("PDF_EMPTY", "The PDF file is empty.")

            if file_info.st_size > MAX_PDF_SIZE_BYTES:
                raise PDFExtractionError("PDF_TOO_LARGE", "The PDF file exceeds the permitted size.")

            if source.read(5) != b"%PDF-":
                raise PDFExtractionError("PDF_INVALID", "The file does not have a valid PDF signature.")

            source.seek(0)

            try:
                reader = PdfReader(source, strict=False)

                if reader.is_encrypted:
                    raise PDFExtractionError("PDF_ENCRYPTED", "Encrypted PDF files are not supported.")

                page_count = len(reader.pages)

                if page_count == 0:
                    raise PDFExtractionError("PDF_NO_PAGES", "The PDF does not contain any pages.")

                if page_count > MAX_PDF_PAGES:
                    raise PDFExtractionError(
                        "PDF_TOO_MANY_PAGES",
                        "The PDF exceeds the permitted page count.",
                    )

                extracted_pages = []
                pages_requiring_ocr = []
                total_text_chars = 0

                for index, page in enumerate(reader.pages, start=1):
                    try:
                        extracted_text = page.extract_text() or ""
                    except Exception as exc:
                        raise PDFExtractionError(
                            "PDF_PAGE_EXTRACTION_FAILED",
                            "Text extraction failed for a PDF page.",
                            page_number=index,
                        ) from exc

                    if not isinstance(extracted_text, str):
                        raise PDFExtractionError(
                            "PDF_PAGE_EXTRACTION_FAILED",
                            "The extracted page content is invalid.",
                            page_number=index,
                        )

                    if len(extracted_text) > MAX_PDF_PAGE_TEXT_CHARS:
                        raise PDFExtractionError(
                            "PDF_PAGE_TEXT_TOO_LARGE",
                            "Extracted text from a PDF page exceeds the permitted size.",
                            page_number=index,
                        )

                    total_text_chars += len(extracted_text)
                    if total_text_chars > MAX_PDF_TOTAL_TEXT_CHARS:
                        raise PDFExtractionError(
                            "PDF_TEXT_TOO_LARGE",
                            "The total extracted PDF text exceeds the permitted size.",
                            page_number=index,
                        )

                    extracted_pages.append(PDFPageText(page_number=index, text=extracted_text))

                    if not extracted_text.strip():
                        pages_requiring_ocr.append(index)

                return PDFExtractionResult(
                    page_count=page_count,
                    pages=tuple(extracted_pages),
                    pages_requiring_ocr=tuple(pages_requiring_ocr),
                )

            except PDFExtractionError:
                raise
            except Exception as exc:
                raise PDFExtractionError(
                    "PDF_INVALID",
                    "The PDF could not be read or parsed.",
                ) from exc

    except PDFExtractionError:
        raise
    except FileNotFoundError as exc:
        raise PDFExtractionError("PDF_NOT_FOUND", "The PDF file was not found.") from exc
    except OSError as exc:
        raise PDFExtractionError("PDF_FILE_ACCESS_FAILED", "The PDF file could not be accessed.") from exc
