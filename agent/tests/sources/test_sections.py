"""Turning a docling document into sections with titles and pages, without docling's models."""

from docling_core.types.doc import BoundingBox, DocItemLabel, DoclingDocument, ProvenanceItem
from docling_core.types.doc.document import TableData

from sources.convert import document_sections


def _on(page: int) -> ProvenanceItem:
    return ProvenanceItem(page_no=page, bbox=BoundingBox(l=0, t=1, r=1, b=0), charspan=(0, 1))


def _bulletin() -> DoclingDocument:
    document = DoclingDocument(name="bulletin")
    document.add_text(DocItemLabel.TEXT, "Cover note", prov=_on(1))
    document.add_heading("Exchange rates", prov=_on(2))
    document.add_text(DocItemLabel.TEXT, "Mean rates", prov=_on(2))
    table = TableData(num_rows=0, num_cols=2)
    table.add_rows([["Currency", "Rate"], ["USD", "129.33"]])
    document.add_table(table, prov=_on(3)).prov.append(_on(4))
    document.add_heading("Interest rates", prov=_on(3))
    document.add_text(DocItemLabel.TEXT, "Repo 9%", prov=_on(3))
    return document


def test_sections_follow_headings_and_keep_the_pages_they_cover() -> None:
    sections = document_sections(_bulletin(), "bulletin.pdf")

    assert [(s.index, s.title, s.pages) for s in sections] == [
        (1, "bulletin.pdf", [1]),
        (2, "Exchange rates", [2, 3, 4]),
        (3, "Interest rates", [3]),
    ]
    assert "| USD | 129.33 |" in sections[1].content


def test_a_heading_with_nothing_under_it_is_still_a_section() -> None:
    document = DoclingDocument(name="x")
    document.add_heading("Alone", prov=_on(1))

    [section] = document_sections(document, "x.pdf")

    assert (section.title, section.content) == ("Alone", "## Alone")
