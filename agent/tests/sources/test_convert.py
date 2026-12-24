"""Converting files and pages into sections of Markdown (architecture §5.4, F10.3)."""

from io import BytesIO
from pathlib import Path

import pytest
from docx import Document
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont

import sources.convert
from sources import SourceError
from sources.convert import DocumentConverter, Section

FIXTURES = Path(__file__).parent.parent / "fixtures" / "sources"
HTML = "text/html"


@pytest.fixture(scope="module")
def converter() -> DocumentConverter:
    """One converter for the module, because docling is slow to load."""
    return DocumentConverter()


def _pdf(*pages: str | None) -> bytes:
    """Build a small PDF with one line of text per page; None makes a broken page."""
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(len(pages)))
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Count {len(pages)} /Kids [{kids}] >>",
    ]
    font = "<< /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >>"
    for i, text in enumerate(pages):
        stream = f"BT /F1 18 Tf 72 700 Td ({text}) Tj ET"
        page = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources {font} "
            f"/Contents {4 + 2 * i} 0 R >>"
        )
        objects += [
            page if text is not None else "null",
            f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        ]
    out = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    out += f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return out


def test_a_csv_becomes_one_section_holding_its_table(converter: DocumentConverter) -> None:
    content = (FIXTURES / "rates.csv").read_bytes()

    sections = converter.convert(content, name="rates.csv", mime_type=None)

    assert sections == [
        Section(
            index=1,
            title="rates.csv",
            pages=[],
            content=(
                "| Date | Currency | Rate |\n"
                "| --- | --- | --- |\n"
                "| 2026-12-14 | USD | 129.33 |\n"
                "| 2026-12-15 | USD | 129,41 \\| mean |"
            ),
        )
    ]


@pytest.mark.parametrize(
    "content",
    [
        "Name;Rate\nCafé;1,5\n".encode("cp1252"),
        "Name\tRate\nCafé\t1,5\n".encode("utf-8-sig"),
        "Name;Rate\nCafé;1,5\n".encode("utf-16"),
    ],
)
def test_csv_separators_and_encodings_are_recognised(
    converter: DocumentConverter, content: bytes
) -> None:
    [section] = converter.convert(content, name="x.csv", mime_type="text/csv; charset=x")

    assert section.content.splitlines()[0] == "| Name | Rate |"
    assert section.content.splitlines()[2] == "| Café | 1,5 |"


def test_a_long_table_is_split_into_parts_that_repeat_the_header(
    converter: DocumentConverter, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sources.convert, "MAX_SECTION_CHARS", 60)
    content = "a,b\n" + "".join(f"{i},value\n" for i in range(12))

    sections = converter.convert(content.encode(), name="x.csv", mime_type=None)

    assert len(sections) > 1
    assert [s.index for s in sections] == list(range(1, len(sections) + 1))
    assert sections[1].title == "x.csv (part 2)"
    assert all(s.content.startswith("| a | b |\n| --- | --- |\n") for s in sections)
    assert all(len(s.content) <= 60 for s in sections)
    rows = [line for s in sections for line in s.content.splitlines()[2:]]
    assert rows == [f"| {i} | value |" for i in range(12)]


def test_each_excel_sheet_is_a_section(converter: DocumentConverter) -> None:
    book = Workbook()
    first = book.active
    assert first is not None
    first.title = "Rates"
    first.append(["Currency", "Rate"])
    first.append(["USD", 129.33])
    first.append([None, None])
    book.create_sheet("Empty")
    book.create_sheet("Notes").append(["=1+1", "two\nlines"])
    stream = BytesIO()
    book.save(stream)

    sections = converter.convert(stream.getvalue(), name="book.xlsx", mime_type=None)

    assert [(s.index, s.title, s.pages) for s in sections] == [(1, "Rates", []), (2, "Notes", [])]
    assert sections[0].content == "| Currency | Rate |\n| --- | --- |\n| USD | 129.33 |"
    assert "two lines" in sections[1].content


def test_html_is_split_by_heading_with_tables_kept_and_scripts_dropped(
    converter: DocumentConverter,
) -> None:
    content = (FIXTURES / "bulletin.html").read_bytes()

    sections = converter.convert(content, name="bulletin", mime_type=HTML)

    assert [s.title for s in sections] == ["Weekly bulletin", "Exchange rates", "Interest rates"]
    assert "Published 18 December 2026." in sections[0].content
    assert "Mean **rates** per unit." in sections[1].content
    assert "| Currency | Rate |\n| --- | --- |\n| USD | 129.33 |" in sections[1].content
    assert "Repo 9%" in sections[2].content
    text = " ".join(s.content for s in sections)
    assert "steal" not in text
    assert "color" not in text
    assert all(s.pages == [] for s in sections)


def test_text_that_looks_like_markup_stays_as_written(converter: DocumentConverter) -> None:
    html = b"<h1>A</h1><p>x_y &lt;b&gt; &amp; z</p>"

    [section] = converter.convert(html, name="page", mime_type=HTML)

    assert "x_y <b> & z" in section.content


@pytest.mark.parametrize(("name", "mime_type"), [("notes.txt", None), ("notes", "text/plain")])
def test_plain_text_is_one_section(
    converter: DocumentConverter, name: str, mime_type: str | None
) -> None:
    [section] = converter.convert(b"USD 129.33\n\n\n\nEUR # 151", name=name, mime_type=mime_type)

    assert section.content == "USD 129.33\n\nEUR # 151"


def test_a_word_document_is_split_by_heading(converter: DocumentConverter) -> None:
    document = Document()
    document.add_heading("Exchange rates", level=1)
    document.add_paragraph("USD 129.33")
    stream = BytesIO()
    document.save(stream)

    [section] = converter.convert(stream.getvalue(), name="rates.docx", mime_type=None)

    assert section.title == "Exchange rates"
    assert "USD 129.33" in section.content


@pytest.mark.parametrize(
    ("content", "name", "message"),
    [
        (b"", "x.csv", "is empty"),
        (b"\n\n", "x.csv", "nothing to read"),
        (b"MZ\x00\x01", "setup.exe", "can't be read"),
        (b"\xd0\xcf\x11\xe0old", "x.xls", "can't be read"),
        (b"not a workbook", "x.xlsx", "isn't a readable Excel file"),
        (b"%PDF-1.4 broken", "x.pdf", "isn't a readable PDF"),
    ],
)
def test_a_file_that_cannot_be_read_is_a_plain_error(
    converter: DocumentConverter, content: bytes, name: str, message: str
) -> None:
    with pytest.raises(SourceError, match=message):
        converter.convert(content, name=name, mime_type=None)


def test_a_workbook_that_unpacks_to_too_much_is_refused(
    converter: DocumentConverter, monkeypatch: pytest.MonkeyPatch
) -> None:
    book = Workbook()
    stream = BytesIO()
    book.save(stream)
    monkeypatch.setattr(sources.convert, "MAX_UNPACKED_BYTES", 100, raising=False)

    with pytest.raises(SourceError, match="too large"):
        converter.convert(stream.getvalue(), name="x.xlsx", mime_type=None)


def test_a_table_with_too_many_cells_is_refused(
    converter: DocumentConverter, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sources.convert, "MAX_TABLE_CELLS", 5, raising=False)

    with pytest.raises(SourceError, match="too large"):
        converter.convert(b"a,b\n1,2\n3,4\n", name="x.csv", mime_type=None)


def test_a_pdf_with_too_many_pages_is_refused(
    converter: DocumentConverter, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sources.convert, "MAX_PDF_PAGES", 1)

    with pytest.raises(SourceError, match=r"2 pages.*at most 1"):
        converter.convert(_pdf("One", "Two"), name="x.pdf", mime_type=None)


def test_a_pdf_page_that_cannot_be_read_is_named(converter: DocumentConverter) -> None:
    with pytest.raises(SourceError, match=r"^Page 2 of x\.pdf could not be read\.$"):
        converter.convert(_pdf("One", None), name="x.pdf", mime_type=None)


@pytest.mark.slow
def test_a_pdf_becomes_sections_with_their_pages(converter: DocumentConverter) -> None:
    sections = converter.convert(
        _pdf("Exchange rates for December", "Interest rates for December"),
        name="download",
        mime_type="application/pdf",
    )

    text = " ".join(s.content for s in sections)
    assert "Exchange rates" in text
    assert "Interest rates" in text
    assert sorted({page for s in sections for page in s.pages}) == [1, 2]


@pytest.mark.slow
def test_words_in_a_picture_in_a_pdf_are_read(converter: DocumentConverter) -> None:
    scan = Image.new("RGB", (1240, 1754), "white")
    words = "Exchange rates for December"
    ImageDraw.Draw(scan).text((120, 200), words, "black", ImageFont.load_default(60))
    pdf = BytesIO()
    scan.save(pdf, "PDF", resolution=150)

    sections = converter.convert(pdf.getvalue(), name="scan.pdf", mime_type=None)

    assert "Exchange rates for December" in " ".join(s.content for s in sections)
