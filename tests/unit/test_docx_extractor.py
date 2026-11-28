import zipfile
import zlib

import pytest
from docx import Document

from app.services.document_processing import docx_extractor
from app.services.document_processing.docx_extractor import (
    DOCXExtractionError,
    extract_docx_text,
)


def create_docx(path, paragraphs=None, tables=None):
    document = Document()

    for text in paragraphs or []:
        document.add_paragraph(text)

    for rows in tables or []:
        table = document.add_table(rows=0, cols=len(rows[0]))
        for row_values in rows:
            cells = table.add_row().cells
            for cell, value in zip(cells, row_values):
                cell.text = value

    document.save(path)
    return path


def test_extracts_paragraphs(tmp_path):
    path = create_docx(
        tmp_path / "paragraphs.docx",
        paragraphs=["First paragraph", "Second paragraph"],
    )

    result = extract_docx_text(path)

    assert result.paragraph_count == 2
    assert result.table_count == 0
    assert "First paragraph" in result.text
    assert "Second paragraph" in result.text


def test_preserves_paragraph_and_table_body_order(tmp_path):
    document = Document()
    document.add_paragraph("Before table")

    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Table left"
    table.cell(0, 1).text = "Table right"

    document.add_paragraph("After table")
    path = tmp_path / "ordered.docx"
    document.save(path)

    result = extract_docx_text(path)

    assert [block.block_type for block in result.blocks] == [
        "paragraph",
        "table",
        "paragraph",
    ]

    assert result.blocks[0].text == "Before table"
    assert "Table left" in result.blocks[1].text
    assert "Table right" in result.blocks[1].text
    assert result.blocks[2].text == "After table"


def test_preserves_marathi_hindi_and_english_unicode(tmp_path):
    expected = "मराठी मजकूर | हिन्दी पाठ | English text"
    path = create_docx(
        tmp_path / "unicode.docx",
        paragraphs=[expected],
    )

    result = extract_docx_text(path)

    assert expected in result.text


def test_extracts_multiple_table_rows_and_cells(tmp_path):
    path = create_docx(
        tmp_path / "table.docx",
        tables=[
            [
                ["Name", "Value"],
                ["Nashik", "Maharashtra"],
            ]
        ],
    )

    result = extract_docx_text(path)

    assert result.table_count == 1
    assert "Name\tValue" in result.text
    assert "Nashik\tMaharashtra" in result.text


def test_reports_empty_text_document(tmp_path):
    path = tmp_path / "empty-text.docx"
    Document().save(path)

    result = extract_docx_text(path)

    assert result.is_empty is True
    assert result.table_count == 0


def test_rejects_empty_file(tmp_path):
    path = tmp_path / "empty.docx"
    path.write_bytes(b"")

    with pytest.raises(DOCXExtractionError) as error:
        extract_docx_text(path)

    assert error.value.code == "DOCX_EMPTY"


def test_rejects_missing_file(tmp_path):
    with pytest.raises(DOCXExtractionError) as error:
        extract_docx_text(tmp_path / "missing.docx")

    assert error.value.code == "DOCX_NOT_FOUND"


def test_rejects_oversized_file(tmp_path, monkeypatch):
    monkeypatch.setattr(docx_extractor, "MAX_DOCX_SIZE_BYTES", 5)
    path = tmp_path / "large.docx"
    path.write_bytes(b"PK123456")

    with pytest.raises(DOCXExtractionError) as error:
        extract_docx_text(path)

    assert error.value.code == "DOCX_TOO_LARGE"


def test_rejects_invalid_signature(tmp_path):
    path = tmp_path / "invalid.docx"
    path.write_bytes(b"NOT A DOCX")

    with pytest.raises(DOCXExtractionError) as error:
        extract_docx_text(path)

    assert error.value.code == "DOCX_INVALID"


def test_rejects_invalid_zip_container(tmp_path):
    path = tmp_path / "invalid-zip.docx"
    path.write_bytes(b"PK this is not a zip archive")

    with pytest.raises(DOCXExtractionError) as error:
        extract_docx_text(path)

    assert error.value.code == "DOCX_INVALID_CONTAINER"


def test_rejects_zip_without_required_docx_parts(tmp_path):
    path = tmp_path / "missing-parts.docx"

    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("random.txt", "not a document")

    with pytest.raises(DOCXExtractionError) as error:
        extract_docx_text(path)

    assert error.value.code == "DOCX_INVALID_CONTAINER"


def test_rejects_dtd_or_entity_declarations(tmp_path):
    path = create_docx(
        tmp_path / "unsafe-xml.docx",
        paragraphs=["Original text"],
    )

    replacement = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<!DOCTYPE w:document [<!ENTITY x "unsafe">]>'
        b'<w:document xmlns:w="http://schemas.openxmlformats.org/'
        b'wordprocessingml/2006/main"><w:body/></w:document>'
    )

    rewritten = tmp_path / "rewritten.docx"

    with zipfile.ZipFile(path, "r") as source:
        with zipfile.ZipFile(rewritten, "w") as target:
            for item in source.infolist():
                data = source.read(item.filename)
                if item.filename == "word/document.xml":
                    data = replacement
                target.writestr(item, data)

    with pytest.raises(DOCXExtractionError) as error:
        extract_docx_text(rewritten)

    assert error.value.code == "DOCX_UNSAFE_XML"


def test_rejects_excessive_extracted_text(tmp_path, monkeypatch):
    monkeypatch.setattr(docx_extractor, "MAX_DOCX_EXTRACTED_CHARS", 5)

    path = create_docx(
        tmp_path / "long-text.docx",
        paragraphs=["This text exceeds the limit"],
    )

    with pytest.raises(DOCXExtractionError) as error:
        extract_docx_text(path)

    assert error.value.code == "DOCX_TEXT_TOO_LARGE"


def test_rejects_excessive_block_count(tmp_path, monkeypatch):
    monkeypatch.setattr(docx_extractor, "MAX_DOCX_BLOCKS", 1)

    path = create_docx(
        tmp_path / "many-blocks.docx",
        paragraphs=["First", "Second"],
    )

    with pytest.raises(DOCXExtractionError) as error:
        extract_docx_text(path)

    assert error.value.code == "DOCX_TOO_MANY_BLOCKS"


def test_rejects_duplicate_zip_entries(tmp_path):
    path = create_docx(
        tmp_path / "duplicate.docx",
        paragraphs=["Text"],
    )

    rewritten = tmp_path / "duplicate-rewritten.docx"

    with zipfile.ZipFile(path, "r") as source:
        with zipfile.ZipFile(rewritten, "w") as target:
            for item in source.infolist():
                target.writestr(item, source.read(item.filename))

            target.writestr(
                "word/document.xml",
                source.read("word/document.xml"),
            )

    with pytest.raises(DOCXExtractionError) as error:
        extract_docx_text(rewritten)

    assert error.value.code == "DOCX_DUPLICATE_ENTRY"


def test_result_text_omits_empty_blocks(tmp_path):
    document = Document()
    document.add_paragraph("")
    document.add_paragraph("Visible text")
    path = tmp_path / "blank-paragraph.docx"
    document.save(path)

    result = extract_docx_text(path)

    assert "Visible text" in result.text
    assert result.paragraph_count >= 2



def test_rejects_utf16_dtd_declaration(tmp_path):
    path = create_docx(
        tmp_path / "utf16-unsafe.docx",
        paragraphs=["Original"],
    )

    replacement = (
        '<?xml version="1.0" encoding="UTF-16"?>'
        '<!DOCTYPE w:document [<!ENTITY x "unsafe">]>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/'
        'wordprocessingml/2006/main"><w:body/></w:document>'
    ).encode("utf-16")

    rewritten = tmp_path / "utf16-rewritten.docx"

    with zipfile.ZipFile(path, "r") as source:
        with zipfile.ZipFile(rewritten, "w") as target:
            for item in source.infolist():
                data = source.read(item.filename)
                if item.filename == "word/document.xml":
                    data = replacement
                target.writestr(item, data)

    with pytest.raises(DOCXExtractionError) as error:
        extract_docx_text(rewritten)

    assert error.value.code == "DOCX_UNSAFE_XML"


def test_rejects_xml_part_over_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(
        docx_extractor,
        "MAX_DOCX_XML_PART_BYTES",
        100,
    )

    path = create_docx(
        tmp_path / "xml-large.docx",
        paragraphs=["A" * 500],
    )

    with pytest.raises(DOCXExtractionError) as error:
        extract_docx_text(path)

    assert error.value.code == "DOCX_XML_PART_TOO_LARGE"


def test_rejects_xml_total_over_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(
        docx_extractor,
        "MAX_DOCX_XML_TOTAL_BYTES",
        100,
    )

    path = create_docx(
        tmp_path / "xml-total-large.docx",
        paragraphs=["Text"],
    )

    with pytest.raises(DOCXExtractionError) as error:
        extract_docx_text(path)

    assert error.value.code == "DOCX_XML_TOTAL_TOO_LARGE"


def test_rejects_invalid_zip_local_signature(tmp_path):
    path = tmp_path / "invalid-local-signature.docx"
    path.write_bytes(b"PK\x05\x06" + b"\x00" * 18)

    with pytest.raises(DOCXExtractionError) as error:
        extract_docx_text(path)

    assert error.value.code == "DOCX_INVALID_CONTAINER"


def test_rejects_excessive_nested_table_depth(tmp_path, monkeypatch):
    monkeypatch.setattr(
        docx_extractor,
        "MAX_DOCX_TABLE_DEPTH",
        0,
    )

    path = create_docx(
        tmp_path / "table-depth.docx",
        tables=[[["Nested test"]]],
    )

    with pytest.raises(DOCXExtractionError) as error:
        extract_docx_text(path)

    assert error.value.code == "DOCX_TABLE_TOO_DEEP"


def test_rejects_excessive_xml_nesting(tmp_path, monkeypatch):
    monkeypatch.setattr(
        docx_extractor,
        "MAX_DOCX_XML_DEPTH",
        3,
    )

    path = create_docx(
        tmp_path / "xml-depth.docx",
        paragraphs=["Depth test"],
    )

    with pytest.raises(DOCXExtractionError) as error:
        extract_docx_text(path)

    assert error.value.code == "DOCX_XML_TOO_DEEP"


def test_secure_parser_configuration():
    parser = docx_extractor.docx_xml_parser.oxml_parser

    assert parser is not None
    assert docx_extractor.docx_xml_parser.element_class_lookup is not None





def test_xml_streaming_clears_elements_and_previous_siblings(
    tmp_path, monkeypatch
):
    path = tmp_path / "streaming.xml.zip"

    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "word/document.xml",
            "<root><item>one</item><item>two</item></root>",
        )

    observed_elements = []
    detached_siblings = []
    original_iterparse = docx_extractor.etree.iterparse

    def tracking_iterparse(*args, **kwargs):
        context = original_iterparse(*args, **kwargs)
        first_item = None

        for event, element in context:
            if event == "end":
                observed_elements.append(element)
                if element.tag == "item" and first_item is None:
                    first_item = element

            yield event, element

            if event == "end" and element.tag == "item" and first_item is not element:
                detached_siblings.append(first_item.getparent() is None)

    monkeypatch.setattr(
        docx_extractor.etree, "iterparse", tracking_iterparse
    )

    with zipfile.ZipFile(path, "r") as archive:
        docx_extractor._validate_xml_parts(archive)

    assert detached_siblings == [True]
    assert observed_elements
    assert all(
        len(element) == 0 and element.text is None and not element.attrib
        for element in observed_elements
    )


def test_validate_archive_closes_archive_on_validation_error(
    tmp_path, monkeypatch
):
    real_zipfile = zipfile.ZipFile
    path = tmp_path / "invalid-parts.zip"

    with real_zipfile(path, "w") as archive:
        archive.writestr("random.txt", "not a DOCX")

    opened_archives = []

    def tracking_zipfile(*args, **kwargs):
        archive = real_zipfile(*args, **kwargs)
        opened_archives.append(archive)
        return archive

    monkeypatch.setattr(
        docx_extractor.zipfile, "ZipFile", tracking_zipfile
    )

    with path.open("rb") as source:
        with pytest.raises(DOCXExtractionError) as error:
            docx_extractor._validate_archive(source)

    assert error.value.code == "DOCX_INVALID_CONTAINER"
    assert len(opened_archives) == 1
    assert opened_archives[0].fp is None


def test_validate_archive_returns_open_archive_on_success(
    tmp_path, monkeypatch
):
    real_zipfile = zipfile.ZipFile
    path = create_docx(
        tmp_path / "valid-archive.docx",
        paragraphs=["Valid document"],
    )

    opened_archives = []

    def tracking_zipfile(*args, **kwargs):
        archive = real_zipfile(*args, **kwargs)
        opened_archives.append(archive)
        return archive

    monkeypatch.setattr(
        docx_extractor.zipfile, "ZipFile", tracking_zipfile
    )

    with path.open("rb") as source:
        archive = docx_extractor._validate_archive(source)
        try:
            assert archive.fp is not None
        finally:
            archive.close()

    assert len(opened_archives) == 1
    assert opened_archives[0].fp is None


def test_validate_archive_closes_archive_on_unexpected_testzip_error(
    tmp_path, monkeypatch
):
    real_zipfile = zipfile.ZipFile
    path = create_docx(
        tmp_path / "unexpected-testzip-error.docx",
        paragraphs=["Valid document"],
    )

    opened_archives = []

    def tracking_zipfile(*args, **kwargs):
        archive = real_zipfile(*args, **kwargs)

        def fail_testzip():
            raise RuntimeError("Simulated testzip failure")

        archive.testzip = fail_testzip
        opened_archives.append(archive)
        return archive

    monkeypatch.setattr(
        docx_extractor.zipfile, "ZipFile", tracking_zipfile
    )

    with path.open("rb") as source:
        with pytest.raises(DOCXExtractionError) as error:
            docx_extractor._validate_archive(source)

    assert error.value.code == "DOCX_INVALID_CONTAINER"
    assert len(opened_archives) == 1
    assert opened_archives[0].fp is None


@pytest.mark.parametrize(
    "failure",
    [
        zlib.error("Simulated decompression failure"),
        EOFError("Simulated truncated ZIP data"),
    ],
)
def test_validate_archive_closes_archive_on_decompression_errors(
    tmp_path, monkeypatch, failure
):
    real_zipfile = zipfile.ZipFile
    path = create_docx(
        tmp_path / "decompression-error.docx",
        paragraphs=["Valid document"],
    )

    opened_archives = []

    def tracking_zipfile(*args, **kwargs):
        archive = real_zipfile(*args, **kwargs)

        def fail_testzip():
            raise failure

        archive.testzip = fail_testzip
        opened_archives.append(archive)
        return archive

    monkeypatch.setattr(
        docx_extractor.zipfile, "ZipFile", tracking_zipfile
    )

    with path.open("rb") as source:
        with pytest.raises(DOCXExtractionError) as error:
            docx_extractor._validate_archive(source)

    assert error.value.code == "DOCX_INVALID_CONTAINER"
    assert len(opened_archives) == 1
    assert opened_archives[0].fp is None

    # Confirm the original exception remains available as the cause.
    assert isinstance(error.value.__cause__, type(failure))
