from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

StoryType = Literal["document", "header", "footer"]


@dataclass(frozen=True)
class ParagraphLocation:
    story: StoryType
    section_index: int
    paragraph_index: int
    table_path: tuple[int, ...] = ()
    row_index: int | None = None
    col_index: int | None = None

    def key(self) -> str:
        table_label = "-".join(str(v) for v in self.table_path) if self.table_path else "root"
        row_label = self.row_index if self.row_index is not None else "-"
        col_label = self.col_index if self.col_index is not None else "-"
        return (
            f"{self.story}|s{self.section_index}|t{table_label}|"
            f"r{row_label}|c{col_label}|p{self.paragraph_index}"
        )

    def display(self) -> str:
        if self.story == "document":
            area = "Body"
        elif self.story == "header":
            area = "Header"
        else:
            area = "Footer"
        if self.table_path:
            return (
                f"{area} / table {'.'.join(str(v) for v in self.table_path)} / "
                f"row {self.row_index} col {self.col_index} / paragraph {self.paragraph_index}"
            )
        return f"{area} / paragraph {self.paragraph_index}"


@dataclass(frozen=True)
class EditableOccurrence:
    occurrence_id: str
    location: ParagraphLocation
    run_start: int
    run_end: int
    text: str
    normalized_text: str
    color_hex: str


@dataclass(frozen=True)
class EditableField:
    field_id: str
    label: str
    value: str
    linked_group_id: str
    occurrences: tuple[EditableOccurrence, ...]
    category: str = "general"
    editable: bool = True

    @property
    def occurrence_count(self) -> int:
        return len(self.occurrences)


@dataclass(frozen=True)
class LogoTarget:
    section_index: int
    left_rel_id: str
    right_rel_id: str | None = None


@dataclass(frozen=True)
class BodyImageTarget:
    rel_id: str
    paragraph_index: int
    purpose: str = "general"


@dataclass(frozen=True)
class TemplateAnalysisResult:
    template_path: Path
    editable_occurrences: tuple[EditableOccurrence, ...]
    logo_targets: tuple[LogoTarget, ...]
    body_image_targets: tuple[BodyImageTarget, ...]
    static_summary: dict[str, str]


@dataclass
class GenerationRequest:
    template_path: Path
    output_docx_path: Path
    field_values: dict[str, str]
    linked_groups: dict[str, bool]
    occurrence_values: dict[str, str] = field(default_factory=dict)
    switch_values: dict[str, bool] = field(default_factory=dict)
    replacement_logo_path: Path | None = None
    replacement_chart_path: Path | None = None
    replacement_chart_paths: list[Path | None] = field(default_factory=list)
    replacement_croqui_path: Path | None = None
    restore_default_logo: bool = False
    export_pdf: bool = False
    measurement_count: int = 1
    measurement_entry_final_values: list[dict[str, str]] = field(default_factory=list)
    photo_records: list[dict[str, str]] = field(default_factory=list)
    force_plain_field_ids: set[str] = field(default_factory=set)
    bold_prefix_by_field_id: dict[str, str] = field(default_factory=dict)
    plain_input_prefix_by_field_id: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class GenerationResult:
    docx_path: Path
    pdf_path: Path | None = None
    replaced_fields: int = 0
    replaced_occurrences: int = 0
    logo_replaced: bool = False
    warnings: tuple[str, ...] = field(default_factory=tuple)
