from __future__ import annotations

from pathlib import Path

from docx import Document

from app.models.entities import GenerationRequest
from app.services.doc_generator import DocGenerator
from app.services.field_extractor import FieldExtractor
from app.services.field_mapper import FieldMapper
from app.services.image_replacer import ImageReplacer
from app.services.pdf_exporter import PdfExporter
from app.services.template_analyzer import TemplateAnalyzer
from app.services.template_repository import TemplateRepository


def test_left_logo_replacement_preserves_right_logo(
    tmp_path: Path,
    sample_template_path: Path,
    sample_logos: tuple[Path, Path, Path],
) -> None:
    _, _, replacement_logo = sample_logos

    root = tmp_path / "project"
    root.mkdir()
    template = root / "editado.docx"
    template.write_bytes(sample_template_path.read_bytes())

    analysis = TemplateAnalyzer().analyze(template)
    fields = FieldMapper().map_fields(template, FieldExtractor().extract(analysis))

    original_doc = Document(template)
    target = analysis.logo_targets[0]
    right_rel = target.right_rel_id
    assert right_rel is not None
    original_right_blob = original_doc.sections[0].header.part.related_parts[right_rel].blob

    generator = DocGenerator(TemplateRepository(root), ImageReplacer(), PdfExporter())
    request = GenerationRequest(
        template_path=template,
        output_docx_path=root / "output" / "logo_changed.docx",
        field_values={field.field_id: field.value for field in fields},
        linked_groups={},
        replacement_logo_path=replacement_logo,
    )
    result = generator.generate(analysis, fields, request)

    changed_doc = Document(result.docx_path)
    changed_right_blob = changed_doc.sections[0].header.part.related_parts[right_rel].blob
    assert changed_right_blob == original_right_blob


def test_restore_default_left_logo(
    tmp_path: Path,
    sample_template_path: Path,
    sample_logos: tuple[Path, Path, Path],
) -> None:
    _, _, replacement_logo = sample_logos

    root = tmp_path / "project"
    root.mkdir()
    template = root / "editado.docx"
    template.write_bytes(sample_template_path.read_bytes())

    analysis = TemplateAnalyzer().analyze(template)
    fields = FieldMapper().map_fields(template, FieldExtractor().extract(analysis))
    generator = DocGenerator(TemplateRepository(root), ImageReplacer(), PdfExporter())

    changed_request = GenerationRequest(
        template_path=template,
        output_docx_path=root / "output" / "changed.docx",
        field_values={field.field_id: field.value for field in fields},
        linked_groups={},
        replacement_logo_path=replacement_logo,
    )
    changed_result = generator.generate(analysis, fields, changed_request)

    restore_request = GenerationRequest(
        template_path=template,
        output_docx_path=root / "output" / "restored.docx",
        field_values={field.field_id: field.value for field in fields},
        linked_groups={},
        restore_default_logo=True,
    )
    restored_result = generator.generate(analysis, fields, restore_request)

    template_doc = Document(template)
    restored_doc = Document(restored_result.docx_path)
    target = analysis.logo_targets[0]
    left_rel = target.left_rel_id

    assert restored_doc.sections[0].header.part.related_parts[left_rel].blob == template_doc.sections[0].header.part.related_parts[left_rel].blob
    assert changed_result.docx_path.exists()


def test_no_upload_keeps_left_slot_blank_and_right_untouched(
    tmp_path: Path,
    sample_template_path: Path,
) -> None:
    root = tmp_path / "project"
    root.mkdir()
    template = root / "editado.docx"
    template.write_bytes(sample_template_path.read_bytes())

    analysis = TemplateAnalyzer().analyze(template)
    fields = FieldMapper().map_fields(template, FieldExtractor().extract(analysis))
    generator = DocGenerator(TemplateRepository(root), ImageReplacer(), PdfExporter())

    src_doc = Document(template)
    target = analysis.logo_targets[0]
    left_rel = target.left_rel_id
    right_rel = target.right_rel_id
    assert right_rel is not None
    src_left_blob = src_doc.sections[0].header.part.related_parts[left_rel].blob
    src_right_blob = src_doc.sections[0].header.part.related_parts[right_rel].blob

    request = GenerationRequest(
        template_path=template,
        output_docx_path=root / "output" / "no_upload_blank_left.docx",
        field_values={field.field_id: field.value for field in fields},
        linked_groups={},
        replacement_logo_path=None,
        restore_default_logo=False,
    )
    result = generator.generate(analysis, fields, request)

    out_doc = Document(result.docx_path)
    out_left_blob = out_doc.sections[0].header.part.related_parts[left_rel].blob
    out_right_blob = out_doc.sections[0].header.part.related_parts[right_rel].blob

    assert out_left_blob != src_left_blob
    assert out_right_blob == src_right_blob
