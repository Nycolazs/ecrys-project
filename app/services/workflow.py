from __future__ import annotations

import logging
from pathlib import Path

from app.models.entities import EditableField, GenerationRequest, GenerationResult, TemplateAnalysisResult
from app.services.doc_generator import DocGenerator
from app.services.field_extractor import FieldExtractor
from app.services.field_mapper import FieldMapper
from app.services.image_replacer import ImageReplacer
from app.services.pdf_exporter import PdfExporter
from app.services.template_analyzer import TemplateAnalyzer
from app.services.template_repository import TemplateReference, TemplateRepository

LOGGER = logging.getLogger("engelinc_documentos.workflow")


class WorkflowService:
    def __init__(self, project_root: Path) -> None:
        self.repository = TemplateRepository(project_root)
        self.analyzer = TemplateAnalyzer()
        self.extractor = FieldExtractor()
        self.mapper = FieldMapper()
        self.doc_generator = DocGenerator(
            template_repository=self.repository,
            image_replacer=ImageReplacer(),
            pdf_exporter=PdfExporter(),
        )

    def load(self) -> tuple[TemplateReference, TemplateAnalysisResult, tuple[EditableField, ...]]:
        template_ref = self.repository.get_default_template()
        analysis = self.analyzer.analyze(template_ref.path)
        extracted = self.extractor.extract(analysis)
        mapped = self.mapper.map_fields(template_ref.path, extracted)
        LOGGER.info("Workflow loaded template %s with %s mapped fields", template_ref.path, len(mapped))
        return template_ref, analysis, mapped

    def generate(
        self,
        analysis: TemplateAnalysisResult,
        fields: tuple[EditableField, ...],
        request: GenerationRequest,
    ) -> GenerationResult:
        return self.doc_generator.generate(analysis=analysis, fields=fields, request=request)

    def pdf_export_available(self) -> bool:
        return self.doc_generator.pdf_export_available()

    def pdf_backend_name(self) -> str | None:
        return self.doc_generator.pdf_backend_name()

    def pdf_unavailable_message(self) -> str:
        return self.doc_generator.pdf_unavailable_message()
