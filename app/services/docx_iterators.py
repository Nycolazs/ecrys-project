from __future__ import annotations

from collections.abc import Iterator

from docx.document import Document as DocumentType
from docx.table import _Cell, Table
from docx.text.paragraph import Paragraph

from app.models.entities import ParagraphLocation


def iter_table_paragraphs(
    table: Table,
    *,
    story: str,
    section_index: int,
    table_path: tuple[int, ...],
) -> Iterator[tuple[ParagraphLocation, Paragraph]]:
    for row_idx, row in enumerate(table.rows):
        for col_idx, cell in enumerate(row.cells):
            yield from iter_cell_paragraphs(
                cell,
                story=story,
                section_index=section_index,
                table_path=table_path,
                row_index=row_idx,
                col_index=col_idx,
            )


def iter_cell_paragraphs(
    cell: _Cell,
    *,
    story: str,
    section_index: int,
    table_path: tuple[int, ...],
    row_index: int,
    col_index: int,
) -> Iterator[tuple[ParagraphLocation, Paragraph]]:
    for p_idx, paragraph in enumerate(cell.paragraphs):
        yield (
            ParagraphLocation(
                story=story,  # type: ignore[arg-type]
                section_index=section_index,
                paragraph_index=p_idx,
                table_path=table_path,
                row_index=row_index,
                col_index=col_index,
            ),
            paragraph,
        )
    for nested_idx, nested_table in enumerate(cell.tables):
        yield from iter_table_paragraphs(
            nested_table,
            story=story,
            section_index=section_index,
            table_path=table_path + (nested_idx,),
        )


def iter_story_paragraphs(
    *,
    doc: DocumentType,
) -> Iterator[tuple[ParagraphLocation, Paragraph]]:
    for p_idx, paragraph in enumerate(doc.paragraphs):
        yield (
            ParagraphLocation(story="document", section_index=0, paragraph_index=p_idx),
            paragraph,
        )

    for t_idx, table in enumerate(doc.tables):
        yield from iter_table_paragraphs(
            table,
            story="document",
            section_index=0,
            table_path=(t_idx,),
        )

    for section_idx, section in enumerate(doc.sections):
        for p_idx, paragraph in enumerate(section.header.paragraphs):
            yield (
                ParagraphLocation(story="header", section_index=section_idx, paragraph_index=p_idx),
                paragraph,
            )
        for t_idx, table in enumerate(section.header.tables):
            yield from iter_table_paragraphs(
                table,
                story="header",
                section_index=section_idx,
                table_path=(t_idx,),
            )

        for p_idx, paragraph in enumerate(section.footer.paragraphs):
            yield (
                ParagraphLocation(story="footer", section_index=section_idx, paragraph_index=p_idx),
                paragraph,
            )
        for t_idx, table in enumerate(section.footer.tables):
            yield from iter_table_paragraphs(
                table,
                story="footer",
                section_index=section_idx,
                table_path=(t_idx,),
            )
