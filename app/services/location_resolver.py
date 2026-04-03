from __future__ import annotations

from docx.document import Document as DocumentType
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph

from app.models.entities import ParagraphLocation


def _resolve_table_path(tables: list[Table], table_path: tuple[int, ...]) -> Table:
    current_tables = tables
    table: Table | None = None
    for idx in table_path:
        table = current_tables[idx]
        if table.rows and table.rows[0].cells:
            current_tables = table.rows[0].cells[0].tables
        else:
            current_tables = []
    if table is None:
        raise IndexError("Table path does not resolve to a table")
    return table


def _resolve_cell(table: Table, row_index: int, col_index: int) -> _Cell:
    return table.rows[row_index].cells[col_index]


def resolve_paragraph(doc: DocumentType, location: ParagraphLocation) -> Paragraph:
    if location.story == "document":
        if not location.table_path:
            return doc.paragraphs[location.paragraph_index]
        table = doc.tables[location.table_path[0]]
        if len(location.table_path) > 1:
            for nested_idx in location.table_path[1:]:
                table = table.rows[0].cells[0].tables[nested_idx]
        assert location.row_index is not None
        assert location.col_index is not None
        cell = table.rows[location.row_index].cells[location.col_index]
        return cell.paragraphs[location.paragraph_index]

    section = doc.sections[location.section_index]
    story = section.header if location.story == "header" else section.footer
    if not location.table_path:
        return story.paragraphs[location.paragraph_index]

    table = story.tables[location.table_path[0]]
    if len(location.table_path) > 1:
        for nested_idx in location.table_path[1:]:
            table = table.rows[0].cells[0].tables[nested_idx]
    assert location.row_index is not None
    assert location.col_index is not None
    cell = table.rows[location.row_index].cells[location.col_index]
    return cell.paragraphs[location.paragraph_index]
