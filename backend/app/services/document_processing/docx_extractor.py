from dataclasses import dataclass
from pathlib import Path

import os
import re
import stat
import zipfile
import zlib

from lxml import etree
from docx import Document
from docx.oxml import parser as docx_xml_parser
from docx.table import Table
from docx.text.paragraph import Paragraph
from docx.oxml.text.paragraph import CT_P
from docx.oxml.table import CT_Tbl

from app.services.document_processing.errors import DocumentExtractionError
from app.services.document_storage import (
    MAX_DOCUMENT_SIZE_BYTES,
    MAX_DOCX_UNCOMPRESSED_BYTES,
    MAX_DOCX_ENTRIES,
    MAX_DOCX_COMPRESSION_RATIO,
)


MAX_DOCX_SIZE_BYTES = MAX_DOCUMENT_SIZE_BYTES
MAX_DOCX_EXTRACTED_CHARS = 10 * 1024 * 1024
MAX_DOCX_BLOCKS = 100_000
MAX_DOCX_TABLE_CELLS = 250_000

MAX_DOCX_XML_PART_BYTES = 20 * 1024 * 1024
MAX_DOCX_XML_TOTAL_BYTES = 50 * 1024 * 1024
MAX_DOCX_XML_DEPTH = 128
MAX_DOCX_TABLE_DEPTH = 32
XML_SCAN_CHUNK_SIZE = 64 * 1024

_DTD_PATTERNS = (
    re.compile(br"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE),
    re.compile(
        br"<\x00!\x00(?:D\x00O\x00C\x00T\x00Y\x00P\x00E\x00|"
        br"E\x00N\x00T\x00I\x00T\x00Y\x00)",
        re.IGNORECASE,
    ),
    re.compile(
        br"\x00<\x00!(?:\x00D\x00O\x00C\x00T\x00Y\x00P\x00E|"
        br"\x00E\x00N\x00T\x00I\x00T\x00Y)",
        re.IGNORECASE,
    ),
)


def _harden_python_docx_parser() -> None:
    """Configure python-docx's parser with explicit secure XML options."""
    old_parser = docx_xml_parser.oxml_parser

    secure_parser = etree.XMLParser(
        remove_blank_text=True,
        resolve_entities=False,
        load_dtd=False,
        no_network=True,
        huge_tree=False,
        recover=False,
    )
    secure_parser.set_element_class_lookup(
        docx_xml_parser.element_class_lookup
    )
    docx_xml_parser.oxml_parser = secure_parser


_harden_python_docx_parser()


class DOCXExtractionError(DocumentExtractionError):
    """Safe, machine-readable DOCX extraction error."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class DOCXBlock:
    block_number: int
    block_type: str
    text: str


@dataclass(frozen=True)
class DOCXExtractionResult:
    blocks: tuple[DOCXBlock, ...]
    paragraph_count: int
    table_count: int

    @property
    def text(self) -> str:
        return "\n".join(block.text for block in self.blocks if block.text)

    @property
    def is_empty(self) -> bool:
        return not self.text.strip()


class _ExtractionLimits:
    def __init__(self):
        self.block_count = 0
        self.cell_count = 0
        self.character_count = 0

    def add_block(self, text: str) -> None:
        self.block_count += 1
        self.character_count += len(text)

        if self.block_count > MAX_DOCX_BLOCKS:
            raise DOCXExtractionError(
                "DOCX_TOO_MANY_BLOCKS",
                "The DOCX document contains too many content blocks.",
            )

        if self.character_count > MAX_DOCX_EXTRACTED_CHARS:
            raise DOCXExtractionError(
                "DOCX_TEXT_TOO_LARGE",
                "The extracted DOCX text exceeds the permitted limit.",
            )

    def add_cell(self) -> None:
        self.cell_count += 1
        if self.cell_count > MAX_DOCX_TABLE_CELLS:
            raise DOCXExtractionError(
                "DOCX_TOO_MANY_CELLS",
                "The DOCX document contains too many table cells.",
            )


def _same_file(opened_info, current_info) -> bool:
    return (
        opened_info.st_dev == current_info.st_dev
        and opened_info.st_ino == current_info.st_ino
        and opened_info.st_size == current_info.st_size
        and opened_info.st_mtime_ns == current_info.st_mtime_ns
    )


def _scan_xml_stream(source, expected_size: int) -> None:
    """Scan XML incrementally; never load an entire XML member into RAM."""
    if expected_size > MAX_DOCX_XML_PART_BYTES:
        raise DOCXExtractionError(
            "DOCX_XML_PART_TOO_LARGE",
            "A DOCX XML part exceeds the permitted size.",
        )

    tail = b""
    total = 0

    while True:
        chunk = source.read(XML_SCAN_CHUNK_SIZE)
        if not chunk:
            break

        total += len(chunk)

        if total > MAX_DOCX_XML_PART_BYTES:
            raise DOCXExtractionError(
                "DOCX_XML_PART_TOO_LARGE",
                "A DOCX XML part exceeds the permitted size.",
            )

        data = tail + chunk

        if any(pattern.search(data) for pattern in _DTD_PATTERNS):
            raise DOCXExtractionError(
                "DOCX_UNSAFE_XML",
                "The DOCX document contains unsupported XML declarations.",
            )

        tail = data[-128:]

    if total != expected_size:
        raise DOCXExtractionError(
            "DOCX_INVALID_CONTAINER",
            "A DOCX XML part has inconsistent size metadata.",
        )



def _validate_xml_parts(archive: zipfile.ZipFile) -> None:
    """Stream-scan and safely parse XML parts with depth and size limits."""
    total_xml_size = 0

    for info in archive.infolist():
        name = info.filename.lower().replace("\\", "/")

        if not (name.endswith(".xml") or name.endswith(".rels")):
            continue

        total_xml_size += info.file_size

        if total_xml_size > MAX_DOCX_XML_TOTAL_BYTES:
            raise DOCXExtractionError(
                "DOCX_XML_TOTAL_TOO_LARGE",
                "The DOCX XML content exceeds the permitted total size.",
            )

        with archive.open(info, "r") as source:
            _scan_xml_stream(source, info.file_size)

        try:
            with archive.open(info, "r") as source:
                depth = 0

                context = etree.iterparse(
                    source,
                    events=("start", "end"),
                    resolve_entities=False,
                    load_dtd=False,
                    no_network=True,
                    huge_tree=False,
                    recover=False,
                )

                for event, element in context:
                    if event == "start":
                        depth += 1
                        if depth > MAX_DOCX_XML_DEPTH:
                            raise DOCXExtractionError(
                                "DOCX_XML_TOO_DEEP",
                                "The DOCX XML nesting depth exceeds the limit.",
                            )
                    else:
                        depth -= 1

                        parent = element.getparent()
                        element.clear()

                        if parent is not None:
                            while element.getprevious() is not None:
                                del parent[0]

        except DOCXExtractionError:
            raise
        except (etree.XMLSyntaxError, ValueError, OSError, RuntimeError) as exc:
            raise DOCXExtractionError(
                "DOCX_UNSAFE_XML",
                "A DOCX XML part could not be safely parsed.",
            ) from exc


def _validate_archive(source) -> zipfile.ZipFile:
    """Validate ZIP security rules using the already-open file handle."""
    archive = None
    validated = False

    try:
        archive = zipfile.ZipFile(source, "r")
        infos = archive.infolist()

        if len(infos) > MAX_DOCX_ENTRIES:
            raise DOCXExtractionError(
                "DOCX_TOO_MANY_ENTRIES",
                "The DOCX archive contains too many entries.",
            )

        names = set()
        total_uncompressed = 0

        for info in infos:
            name = info.filename.replace("\\", "/")
            parts = name.split("/")

            if (
                name.startswith("/")
                or re.match(r"^[A-Za-z]:", name)
                or ".." in parts
                or "\x00" in name
            ):
                raise DOCXExtractionError(
                    "DOCX_UNSAFE_PATH",
                    "The DOCX archive contains an unsafe path.",
                )

            if name in names:
                raise DOCXExtractionError(
                    "DOCX_DUPLICATE_ENTRY",
                    "The DOCX archive contains duplicate entries.",
                )
            names.add(name)

            unix_mode = (info.external_attr >> 16) & 0o170000

            if unix_mode == 0o120000 or (info.flag_bits & 0x1):
                raise DOCXExtractionError(
                    "DOCX_UNSUPPORTED_ENTRY",
                    "The DOCX archive contains an unsupported entry.",
                )

            if info.file_size < 0 or info.compress_size < 0:
                raise DOCXExtractionError(
                    "DOCX_INVALID_CONTAINER",
                    "The DOCX archive contains invalid size metadata.",
                )

            total_uncompressed += info.file_size

            if total_uncompressed > MAX_DOCX_UNCOMPRESSED_BYTES:
                raise DOCXExtractionError(
                    "DOCX_EXPANSION_TOO_LARGE",
                    "The DOCX expanded content exceeds the permitted limit.",
                )

            if info.file_size:
                ratio = info.file_size / max(info.compress_size, 1)
                if ratio > MAX_DOCX_COMPRESSION_RATIO:
                    raise DOCXExtractionError(
                        "DOCX_COMPRESSION_RATIO_TOO_HIGH",
                        "The DOCX archive compression ratio is unsafe.",
                    )

        required = {"[Content_Types].xml", "word/document.xml"}

        if not required.issubset(names):
            raise DOCXExtractionError(
                "DOCX_INVALID_CONTAINER",
                "The DOCX archive is missing required document parts.",
            )

        if archive.testzip() is not None:
            raise DOCXExtractionError(
                "DOCX_INVALID_CONTAINER",
                "The DOCX archive integrity check failed.",
            )

        validated = True
        return archive

    except DOCXExtractionError:
        raise
    except (
        zipfile.BadZipFile,
        OSError,
        RuntimeError,
        NotImplementedError,
        zlib.error,
        EOFError,
    ) as exc:
        raise DOCXExtractionError(
            "DOCX_INVALID_CONTAINER",
            "The DOCX archive could not be safely inspected.",
        ) from exc
    finally:
        if archive is not None and not validated:
            archive.close()

def _extract_cell_content(
    cell,
    limits: _ExtractionLimits,
    table_depth: int,
) -> str:
    parts = []

    for child in cell._tc.iterchildren():
        if isinstance(child, CT_P):
            parts.append(Paragraph(child, cell).text or "")

        elif isinstance(child, CT_Tbl):
            nested = Table(child, cell)
            parts.append(
                _extract_table_text(nested, limits, table_depth + 1)
            )

    return "\n".join(parts)


def _extract_table_text(
    table,
    limits: _ExtractionLimits,
    table_depth: int = 1,
) -> str:
    if table_depth > MAX_DOCX_TABLE_DEPTH:
        raise DOCXExtractionError(
            "DOCX_TABLE_TOO_DEEP",
            "The DOCX nested table depth exceeds the permitted limit.",
        )

    rows_text = []

    for row in table.rows:
        cells_text = []

        for cell in row.cells:
            limits.add_cell()
            cells_text.append(
                _extract_cell_content(cell, limits, table_depth)
            )

        rows_text.append("\t".join(cells_text))

    return "\n".join(rows_text)


def extract_docx_text(file_path: str | Path) -> DOCXExtractionResult:
    path = Path(file_path)

    try:
        if path.is_symlink():
            raise DOCXExtractionError(
                "DOCX_INVALID_FILE",
                "Symbolic-link document paths are not supported.",
            )

        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
        flags |= getattr(os, "O_NOFOLLOW", 0)

        try:
            descriptor = os.open(path, flags)
        except FileNotFoundError:
            raise

        with os.fdopen(descriptor, "rb") as source:
            opened_info = os.fstat(source.fileno())

            if not stat.S_ISREG(opened_info.st_mode):
                raise DOCXExtractionError(
                    "DOCX_INVALID_FILE",
                    "The supplied DOCX path is not a regular file.",
                )

            if opened_info.st_size <= 0:
                raise DOCXExtractionError(
                    "DOCX_EMPTY",
                    "The DOCX file is empty.",
                )

            if opened_info.st_size > MAX_DOCX_SIZE_BYTES:
                raise DOCXExtractionError(
                    "DOCX_TOO_LARGE",
                    "The DOCX file exceeds the permitted size.",
                )

            signature = source.read(4)

            if signature != b"PK\x03\x04":
                error_code = (
                    "DOCX_INVALID_CONTAINER"
                    if signature[:2] == b"PK"
                    else "DOCX_INVALID"
                )
                raise DOCXExtractionError(
                    error_code,
                    "The file does not have a valid DOCX ZIP signature.",
                )

            source.seek(0)
            archive = _validate_archive(source)

            try:
                _validate_xml_parts(archive)
            finally:
                archive.close()

            source.seek(0)

            try:
                document = Document(source)
                limits = _ExtractionLimits()
                blocks = []
                paragraph_count = 0
                table_count = 0

                for child in document.element.body.iterchildren():
                    if isinstance(child, CT_P):
                        text = Paragraph(child, document).text or ""
                        block_type = "paragraph"
                        paragraph_count += 1

                    elif isinstance(child, CT_Tbl):
                        text = _extract_table_text(
                            Table(child, document),
                            limits,
                        )
                        block_type = "table"
                        table_count += 1

                    else:
                        continue

                    limits.add_block(text)
                    blocks.append(
                        DOCXBlock(
                            block_number=len(blocks) + 1,
                            block_type=block_type,
                            text=text,
                        )
                    )

                if path.is_symlink():
                    raise DOCXExtractionError(
                        "DOCX_INVALID_FILE",
                        "The document path changed during extraction.",
                    )

                current_info = path.stat()

                if not _same_file(opened_info, current_info):
                    raise DOCXExtractionError(
                        "DOCX_FILE_CHANGED",
                        "The document changed during extraction.",
                    )

                return DOCXExtractionResult(
                    blocks=tuple(blocks),
                    paragraph_count=paragraph_count,
                    table_count=table_count,
                )

            except DOCXExtractionError:
                raise
            except Exception as exc:
                raise DOCXExtractionError(
                    "DOCX_PARSE_FAILED",
                    "The DOCX document could not be parsed.",
                ) from exc

    except DOCXExtractionError:
        raise
    except FileNotFoundError as exc:
        raise DOCXExtractionError(
            "DOCX_NOT_FOUND",
            "The DOCX file was not found.",
        ) from exc
    except OSError as exc:
        raise DOCXExtractionError(
            "DOCX_FILE_ACCESS_FAILED",
            "The DOCX file could not be accessed.",
        ) from exc
