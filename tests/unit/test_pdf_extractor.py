import pytest

from app.services.document_processing import pdf_extractor
from app.services.document_processing.pdf_extractor import (
    PDFExtractionError,
    extract_pdf_text,
)


class FakePage:
    def __init__(self, text="", error=None):
        self.text = text
        self.error = error

    def extract_text(self):
        if self.error:
            raise self.error
        return self.text


class FakePdfReader:
    pages = []

    def __init__(self, source, strict=False):
        self.is_encrypted = False
        self.pages = type(self).pages


def write_pdf_signature(path, content=b"test"):
    path.write_bytes(b"%PDF-" + content)
    return path


def test_extracts_text_page_by_page(tmp_path, monkeypatch):
    FakePdfReader.pages = [
        FakePage("First page"),
        FakePage("Second page"),
    ]
    monkeypatch.setattr(pdf_extractor, "PdfReader", FakePdfReader)

    result = extract_pdf_text(write_pdf_signature(tmp_path / "sample.pdf"))

    assert result.page_count == 2
    assert result.pages[0].page_number == 1
    assert result.pages[0].text == "First page"
    assert result.pages[1].page_number == 2
    assert result.pages[1].text == "Second page"
    assert result.pages_requiring_ocr == ()
    assert result.requires_ocr is False


def test_preserves_marathi_hindi_and_english_unicode(tmp_path, monkeypatch):
    expected = "मराठी मजकूर | हिन्दी पाठ | English text"
    FakePdfReader.pages = [FakePage(expected)]
    monkeypatch.setattr(pdf_extractor, "PdfReader", FakePdfReader)

    result = extract_pdf_text(write_pdf_signature(tmp_path / "unicode.pdf"))

    assert result.pages[0].text == expected


def test_identifies_empty_pages_for_future_ocr(tmp_path, monkeypatch):
    FakePdfReader.pages = [
        FakePage("Readable text"),
        FakePage("   "),
        FakePage(""),
    ]
    monkeypatch.setattr(pdf_extractor, "PdfReader", FakePdfReader)

    result = extract_pdf_text(write_pdf_signature(tmp_path / "ocr.pdf"))

    assert result.pages_requiring_ocr == (2, 3)
    assert result.requires_ocr is True


def test_rejects_empty_file(tmp_path):
    path = tmp_path / "empty.pdf"
    path.write_bytes(b"")

    with pytest.raises(PDFExtractionError) as error:
        extract_pdf_text(path)

    assert error.value.code == "PDF_EMPTY"


def test_rejects_oversized_file(tmp_path, monkeypatch):
    monkeypatch.setattr(pdf_extractor, "MAX_PDF_SIZE_BYTES", 5)
    path = tmp_path / "large.pdf"
    path.write_bytes(b"%PDF-123456")

    with pytest.raises(PDFExtractionError) as error:
        extract_pdf_text(path)

    assert error.value.code == "PDF_TOO_LARGE"


def test_rejects_invalid_pdf_signature(tmp_path):
    path = tmp_path / "invalid.pdf"
    path.write_bytes(b"NOT A PDF")

    with pytest.raises(PDFExtractionError) as error:
        extract_pdf_text(path)

    assert error.value.code == "PDF_INVALID"


def test_rejects_missing_file(tmp_path):
    with pytest.raises(PDFExtractionError) as error:
        extract_pdf_text(tmp_path / "missing.pdf")

    assert error.value.code == "PDF_NOT_FOUND"


def test_rejects_encrypted_pdf(tmp_path, monkeypatch):
    class EncryptedReader:
        def __init__(self, source, strict=False):
            self.is_encrypted = True

    monkeypatch.setattr(pdf_extractor, "PdfReader", EncryptedReader)

    with pytest.raises(PDFExtractionError) as error:
        extract_pdf_text(write_pdf_signature(tmp_path / "encrypted.pdf"))

    assert error.value.code == "PDF_ENCRYPTED"


def test_maps_page_extraction_error(tmp_path, monkeypatch):
    FakePdfReader.pages = [
        FakePage(error=ValueError("internal parser detail")),
    ]
    monkeypatch.setattr(pdf_extractor, "PdfReader", FakePdfReader)

    with pytest.raises(PDFExtractionError) as error:
        extract_pdf_text(write_pdf_signature(tmp_path / "broken-page.pdf"))

    assert error.value.code == "PDF_PAGE_EXTRACTION_FAILED"
    assert error.value.page_number == 1


def test_rejects_pdf_with_too_many_pages(tmp_path, monkeypatch):
    FakePdfReader.pages = [
        FakePage("page") for _ in range(pdf_extractor.MAX_PDF_PAGES + 1)
    ]
    monkeypatch.setattr(pdf_extractor, "PdfReader", FakePdfReader)

    with pytest.raises(PDFExtractionError) as error:
        extract_pdf_text(write_pdf_signature(tmp_path / "too-many-pages.pdf"))

    assert error.value.code == "PDF_TOO_MANY_PAGES"


def test_rejects_page_with_excessive_extracted_text(tmp_path, monkeypatch):
    monkeypatch.setattr(pdf_extractor, "MAX_PDF_PAGE_TEXT_CHARS", 5)
    FakePdfReader.pages = [FakePage("123456")]
    monkeypatch.setattr(pdf_extractor, "PdfReader", FakePdfReader)

    with pytest.raises(PDFExtractionError) as error:
        extract_pdf_text(write_pdf_signature(tmp_path / "large-page-text.pdf"))

    assert error.value.code == "PDF_PAGE_TEXT_TOO_LARGE"
    assert error.value.page_number == 1


def test_rejects_excessive_total_extracted_text(tmp_path, monkeypatch):
    monkeypatch.setattr(pdf_extractor, "MAX_PDF_PAGE_TEXT_CHARS", 10)
    monkeypatch.setattr(pdf_extractor, "MAX_PDF_TOTAL_TEXT_CHARS", 5)
    FakePdfReader.pages = [FakePage("123"), FakePage("456")]
    monkeypatch.setattr(pdf_extractor, "PdfReader", FakePdfReader)

    with pytest.raises(PDFExtractionError) as error:
        extract_pdf_text(write_pdf_signature(tmp_path / "large-total-text.pdf"))

    assert error.value.code == "PDF_TEXT_TOO_LARGE"
    assert error.value.page_number == 2
