from __future__ import annotations

from pathlib import Path

from app.services.field_extractor import FieldExtractor
from app.services.field_mapper import FieldMapper
from app.services.template_analyzer import TemplateAnalyzer


def test_field_extractor_groups_by_linked_group(sample_template_path: Path) -> None:
    analysis = TemplateAnalyzer().analyze(sample_template_path)
    fields = FieldExtractor().extract(analysis)

    assert len(fields) < len(analysis.editable_occurrences)
    assert any(field.occurrence_count > 1 for field in fields)


def test_field_mapper_creates_labels_and_categories(sample_template_path: Path) -> None:
    analysis = TemplateAnalyzer().analyze(sample_template_path)
    extracted = FieldExtractor().extract(analysis)
    mapped = FieldMapper().map_fields(sample_template_path, extracted)

    assert len(mapped) == len(extracted)
    assert all(field.label for field in mapped)
    assert all(field.category for field in mapped)
    assert any(field.label == "NOME DA EMPRESA" for field in mapped)
    assert any(field.label == "QUANTIDADE DE FOLHAS" for field in mapped)
