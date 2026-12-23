"""Convert files and pages into sections of Markdown (architecture §5.4).

CSV and Excel files are read directly. Everything else goes through docling, whose
document is cut at its headings, with tables kept as tables. Every section stays
small enough for one tool result: a longer one is split into parts, and a table that
is split repeats its header.
"""

import csv
import io
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, time
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Any, Literal, Protocol

import pypdfium2  # type: ignore[import-untyped]  # the library ships no stubs
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import BaseModel, field_validator

from sources import SourceError
from utils import storable

if TYPE_CHECKING:
    from docling.document_converter import DocumentConverter as DoclingConverter
    from docling_core.types.doc import DoclingDocument

MAX_SECTION_CHARS = 40_000  # about 10,000 tokens, a comfortable tool result
MAX_PDF_PAGES = 500
MAX_TABLE_CELLS = 2_000_000  # in one CSV file or workbook; all of it is held in memory
MAX_UNPACKED_BYTES = 500 * 1024 * 1024  # a small zipped document can unpack to gigabytes
SNIFFED_ROWS = 50

type Kind = Literal["csv", "xlsx", "txt", "pdf", "html", "docx", "md"]

_KINDS_BY_MIME: dict[str, Kind] = {
    "text/csv": "csv",
    "text/tab-separated-values": "csv",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/pdf": "pdf",
    "text/html": "html",
    "application/xhtml+xml": "html",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "text/markdown": "md",
}
_KINDS_BY_SUFFIX: dict[str, Kind] = {
    ".csv": "csv",
    ".tsv": "csv",
    ".xlsx": "xlsx",
    ".xlsm": "xlsx",
    ".pdf": "pdf",
    ".html": "html",
    ".htm": "html",
    ".docx": "docx",
    ".md": "md",
    ".txt": "txt",
}


class Section(BaseModel):
    """One section of a converted source."""

    index: int
    """Its place in the source, from 1."""
    title: str
    pages: list[int]
    """The pages it covers; empty for sources without pages."""
    content: str
    """Its Markdown."""

    @field_validator("title", "content")
    @classmethod
    def _storable(cls, value: str) -> str:
        return storable(value)


class Converter(Protocol):
    """Turns a source's content into sections."""

    def convert(self, content: bytes, *, name: str, mime_type: str | None) -> list[Section]:
        """Convert `content`, using its name and declared type to tell what it is."""


@dataclass
class _Block:
    """A piece of a section, such as a paragraph or a table, and the pages it is on."""

    text: str
    pages: list[int] = field(default_factory=list)


@dataclass
class _Draft:
    """A section being gathered, before it is split and numbered."""

    title: str
    blocks: list[_Block] = field(default_factory=list)


class DocumentConverter:
    """Reads CSV and Excel files directly and everything else with docling."""

    def __init__(self) -> None:
        """Start without docling, which is loaded when the first document needs it."""
        self._docling: DoclingConverter | None = None

    def convert(self, content: bytes, *, name: str, mime_type: str | None) -> list[Section]:
        """Convert a source into sections.

        Args:
            content: The file's or page's bytes.
            name: Its name, used for titles, messages and, by its suffix, its type.
            mime_type: The type a site declared, or None.

        Returns:
            The sections, numbered from 1.

        Raises:
            SourceError: If the content is empty, of a kind Fumbo can't read,
                damaged, or over a size or page limit.
        """
        if not content:
            raise SourceError(f"{name} is empty.")
        kind = _kind_of(content, name, mime_type)
        if kind in ("xlsx", "docx"):
            _check_unpacked_size(content, name, "Excel" if kind == "xlsx" else "Word")
        match kind:
            case "csv":
                drafts = [_Draft(name, _table_blocks(_csv_rows(content, name)))]
            case "xlsx":
                drafts = _sheets(content, name)
            case "txt":
                text = _decode(content)
                drafts = [_Draft(name, [_Block(p) for p in text.split("\n\n") if p.strip()])]
            case _:
                return self._with_docling(content, name, kind)
        return _finish(drafts, name)

    def _with_docling(self, content: bytes, name: str, kind: Kind) -> list[Section]:
        if kind == "pdf":
            _check_pdf(content, name)
        # docling pulls in PyTorch, which takes seconds and hundreds of megabytes to load,
        # so only a worker that converts a document pays for it.
        from docling.datamodel.base_models import ConversionStatus, DocumentStream, InputFormat
        from docling.document_converter import DocumentConverter as DoclingConverter
        from docling.exceptions import ConversionError

        if self._docling is None:
            self._docling = DoclingConverter(
                allowed_formats=[
                    InputFormat.PDF,
                    InputFormat.HTML,
                    InputFormat.DOCX,
                    InputFormat.MD,
                ]
            )
        try:
            result = self._docling.convert(
                DocumentStream(name=f"source.{kind}", stream=io.BytesIO(content))
            )
        except ConversionError as e:
            raise SourceError(f"{name} could not be read.") from e
        if result.status != ConversionStatus.SUCCESS:
            read = set(result.document.pages)
            missing = [page for page in range(1, result.input.page_count + 1) if page not in read]
            if missing:
                raise SourceError(_unreadable_page(missing[0], name))
            raise SourceError(f"Part of {name} could not be read.")
        return document_sections(result.document, name)


def _kind_of(content: bytes, name: str, mime_type: str | None) -> Kind:
    if content.startswith(b"%PDF-"):
        return "pdf"
    declared = (mime_type or "").partition(";")[0].strip().lower()
    kind = _KINDS_BY_MIME.get(declared) or _KINDS_BY_SUFFIX.get(PurePosixPath(name).suffix.lower())
    if kind is None and declared == "text/plain":
        kind = "txt"
    if kind is None:
        raise SourceError(
            f"{name} is a kind of file that can't be read. Fumbo reads PDF, Excel (.xlsx), "
            "CSV, Word (.docx), text and web pages."
        )
    return kind


def _finish(drafts: list[_Draft], name: str) -> list[Section]:
    """Split long sections into parts, number them all, and refuse a source with none."""
    sections: list[Section] = []
    for draft in drafts:
        parts = list(_parts(draft.blocks))
        for number, part in enumerate(parts, 1):
            sections.append(
                Section(
                    index=len(sections) + 1,
                    title=draft.title if number == 1 else f"{draft.title} (part {number})",
                    pages=sorted({page for block in part for page in block.pages}),
                    content="\n\n".join(block.text for block in part),
                )
            )
    if not sections:
        raise SourceError(f"There is nothing to read in {name}.")
    return sections


def _parts(blocks: list[_Block]) -> Iterator[list[_Block]]:
    part: list[_Block] = []
    size = 0
    for block in blocks:
        for start in range(0, len(block.text), MAX_SECTION_CHARS):
            piece = _Block(block.text[start : start + MAX_SECTION_CHARS], block.pages)
            if part and size + len(piece.text) + 2 > MAX_SECTION_CHARS:
                yield part
                part, size = [], 0
            part.append(piece)
            size += len(piece.text) + 2
    if part:
        yield part


# --- Tables --------------------------------------------------------------------------------


def _table_blocks(rows: Iterable[list[str]], pages: list[int] | None = None) -> list[_Block]:
    """Render rows as Markdown, the first as the header, in blocks that each fit a section."""
    kept = [row for row in rows if any(cell.strip() for cell in row)]
    if not kept:
        return []
    width = max(map(len, kept))
    lines = [_table_line(row + [""] * (width - len(row))) for row in kept]
    header = f"{lines[0]}\n{_table_line(['---'] * width)}"
    blocks: list[_Block] = []
    text = header
    for line in lines[1:]:
        if len(text) + len(line) + 1 > MAX_SECTION_CHARS and text != header:
            blocks.append(_Block(text, pages or []))
            text = header
        text += f"\n{line}"
    blocks.append(_Block(text, pages or []))
    return blocks


def _table_line(cells: list[str]) -> str:
    return f"| {' | '.join(' '.join(cell.split()).replace('|', '\\|') for cell in cells)} |"


def _limited(rows: Iterable[list[str]], name: str) -> Iterator[list[str]]:
    cells = 0
    for row in rows:
        cells += max(len(row), 1)
        if cells > MAX_TABLE_CELLS:
            raise SourceError(f"{name} is too large; the limit is {MAX_TABLE_CELLS:,} cells.")
        yield row


def _decode(content: bytes) -> str:
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        return content.decode("utf-16", errors="replace")
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("cp1252", errors="replace")  # what older Excel exports use


def _csv_rows(content: bytes, name: str) -> list[list[str]]:
    text = _decode(content)
    try:
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=_delimiter(text))
        return list(_limited(reader, name))
    except csv.Error as e:
        raise SourceError(f"{name} isn't a readable CSV file.") from e


def _delimiter(text: str) -> str:
    """Pick the separator that cuts the first rows into the same number of columns."""

    def _score(delimiter: str) -> tuple[float, int]:
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
        widths = [len(row) for row, _ in zip(reader, range(SNIFFED_ROWS), strict=False) if row]
        usual = max(set(widths), key=widths.count, default=1)
        return (widths.count(usual) / len(widths), usual) if usual > 1 else (0, 1)

    return max(",;\t|", key=_score)


def _check_unpacked_size(content: bytes, name: str, kind: str) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            unpacked = sum(entry.file_size for entry in archive.infolist())
    except zipfile.BadZipFile as e:
        raise SourceError(f"{name} isn't a readable {kind} file.") from e
    if unpacked > MAX_UNPACKED_BYTES:
        raise SourceError(
            f"{name} is too large; the limit is {MAX_UNPACKED_BYTES // 1024**2} MB unpacked."
        )


def _sheets(content: bytes, name: str) -> list[_Draft]:
    try:
        # data_only reads the values Excel saved, so no formula is evaluated here.
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        try:
            return [
                _Draft(
                    sheet.title,
                    _table_blocks(
                        _limited(
                            ([_cell_text(v) for v in row] for row in sheet.values),
                            name,
                        )
                    ),
                )
                for sheet in book.worksheets
            ]
        finally:
            book.close()
    except (InvalidFileException, KeyError, ValueError, zipfile.BadZipFile) as e:
        raise SourceError(f"{name} isn't a readable Excel file.") from e


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return (value.date() if value.time() == time() else value).isoformat()
    return str(value)


# --- Documents -----------------------------------------------------------------------------


def _unreadable_page(page: int, name: str) -> str:
    return f"Page {page} of {name} could not be read."


def _check_pdf(content: bytes, name: str) -> None:
    """Refuse a damaged, locked or over-long PDF before the slow conversion starts."""
    try:
        document = pypdfium2.PdfDocument(content)
    except pypdfium2.PdfiumError as e:
        raise SourceError(
            f"{name} isn't a readable PDF. It may be damaged or need a password."
        ) from e
    try:
        count = len(document)
        if count > MAX_PDF_PAGES:
            raise SourceError(f"{name} has {count} pages; Fumbo reads at most {MAX_PDF_PAGES}.")
        for index in range(count):
            try:
                document[index].close()
            except pypdfium2.PdfiumError as e:
                raise SourceError(_unreadable_page(index + 1, name)) from e
    finally:
        document.close()


def document_sections(document: "DoclingDocument", name: str) -> list[Section]:
    """Cut a docling document into sections at its headings.

    Args:
        document: The converted document.
        name: The title for anything before the first heading.

    Returns:
        The sections, each with the pages its elements are on.

    Raises:
        SourceError: If the document holds nothing.
    """
    from docling_core.transforms.serializer.markdown import MarkdownDocSerializer, MarkdownParams
    from docling_core.types.doc import ContentLayer, DocItem, SectionHeaderItem, TableItem
    from docling_core.types.doc.document import GroupItem, InlineGroup, ListGroup, TitleItem

    # docling files what a web page has before its first heading under furniture. In a PDF
    # that layer is the running headers and footers, repeated on every page.
    layers = {ContentLayer.BODY} if document.pages else {ContentLayer.BODY, ContentLayer.FURNITURE}
    serializer = MarkdownDocSerializer(
        doc=document,
        params=MarkdownParams(
            layers=layers, escape_html=False, escape_underscores=False, image_placeholder=""
        ),
    )
    drafts = [_Draft(name)]
    seen: set[str] = set()
    for item, _ in document.iterate_items(with_groups=True, included_content_layers=layers):
        if item.self_ref in seen:
            continue
        if isinstance(item, GroupItem) and not isinstance(item, ListGroup | InlineGroup):
            continue  # only a container: its items, headings included, come next
        pages = [p.page_no for p in item.prov] if isinstance(item, DocItem) else []
        if isinstance(item, TitleItem | SectionHeaderItem):
            drafts.append(_Draft(item.text))
        if isinstance(item, TableItem):
            seen.add(item.self_ref)
            rows = [[cell.text for cell in row] for row in item.data.grid]
            drafts[-1].blocks += _table_blocks(rows, pages)
            continue
        text = serializer.serialize(item=item, visited=seen).text
        if text.strip():
            drafts[-1].blocks.append(_Block(text, pages))
    return _finish(drafts, name)
