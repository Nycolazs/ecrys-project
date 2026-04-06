from __future__ import annotations

import copy
import io
import logging
import re
import shutil
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Emu, Pt, RGBColor, Twips
from docx.text.paragraph import Paragraph
from PIL import Image, ImageDraw, ImageFont, ImageOps

from app.models.entities import EditableField, GenerationRequest, GenerationResult, TemplateAnalysisResult
from app.services.docx_iterators import iter_story_paragraphs
from app.services.image_replacer import ImageReplacer
from app.services.location_resolver import resolve_paragraph
from app.services.measurement_block_manager import MeasurementBlockManager
from app.services.pdf_exporter import PdfExporter
from app.services.template_repository import TemplateRepository

LOGGER = logging.getLogger("engelinc_documentos.doc_generator")
LEGACY_COMPANY_NAME = "LA PLACE CONDOMINIUM"
LEGACY_COMPANY_ADDRESS_UPPER = "RUA BENTO ALBUQUERQUE, S/N, PAPICU, FORTALEZA/CE"
LEGACY_COMPANY_ADDRESS_INLINE = "Rua Bento Albuquerque, 2300, Papicu, Fortaleza/CE"
LEGACY_LITERAL_GROUPS: tuple[tuple[str, ...], ...] = (
    (LEGACY_COMPANY_NAME,),
    (LEGACY_COMPANY_ADDRESS_UPPER, LEGACY_COMPANY_ADDRESS_INLINE),
)

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_WP_NS = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
_A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
_PHOTO_COUNTER_FONT_HALF_POINTS = 22
_PHOTO_COUNTER_MIN_GUTTER_TWIPS = 240


def _w(tag: str) -> str:
    return f"{{{_W_NS}}}{tag}"


@dataclass(frozen=True)
class _PhotoGallerySlot:
    image_cell: object
    image_paragraph: object
    blip: object
    caption_paragraph: object | None
    description_paragraph: object | None


class DocGenerator:
    def __init__(
        self,
        template_repository: TemplateRepository,
        image_replacer: ImageReplacer,
        pdf_exporter: PdfExporter,
    ) -> None:
        self._template_repository = template_repository
        self._image_replacer = image_replacer
        self._pdf_exporter = pdf_exporter
        self._measurement_block_manager = MeasurementBlockManager()

    def pdf_export_available(self) -> bool:
        return self._pdf_exporter.is_available()

    def pdf_backend_name(self) -> str | None:
        return self._pdf_exporter.available_backend()

    def pdf_unavailable_message(self) -> str:
        return self._pdf_exporter.unavailable_message()

    def generate(
        self,
        analysis: TemplateAnalysisResult,
        fields: tuple[EditableField, ...],
        request: GenerationRequest,
    ) -> GenerationResult:
        copied_path = self._template_repository.copy_template_to(request.output_docx_path)
        doc = Document(copied_path)

        # Identify measurement blocks before any text changes so element references are stable
        block_info = self._measurement_block_manager.identify_blocks(doc)

        value_map = self._build_value_map(fields, request.field_values, request.linked_groups)
        page_count_fields = tuple(field for field in fields if field.label == "QUANTIDADE DE FOLHAS")
        page_count_field_ids = {field.field_id for field in page_count_fields}

        replaced_fields = 0
        replaced_occurrences = 0

        for field in fields:
            if field.field_id in page_count_field_ids:
                continue
            new_value = value_map[field.field_id]
            if new_value != field.value:
                replaced_fields += 1

        for field in fields:
            if field.field_id in page_count_field_ids:
                continue
            for occ in sorted(field.occurrences, key=lambda o: (o.location.key(), -o.run_start)):
                paragraph = resolve_paragraph(doc, occ.location)
                runs = paragraph.runs
                if not runs or occ.run_end >= len(runs):
                    continue
                force_plain = field.field_id in request.force_plain_field_ids
                bold_prefix = request.bold_prefix_by_field_id.get(field.field_id, "")
                plain_prefix = request.plain_input_prefix_by_field_id.get(field.field_id, "")
                styled_prefix = bold_prefix + plain_prefix
                base_value = request.occurrence_values.get(occ.occurrence_id, value_map[field.field_id])
                target_text = self._adapt_text_for_occurrence(base_value, occ.text)
                lead_run = runs[occ.run_start]
                if styled_prefix and target_text.startswith(styled_prefix):
                    typed_text = target_text[len(styled_prefix):]
                    lead_run.text = bold_prefix
                    lead_run.font.color.rgb = RGBColor(0x00, 0x00, 0x00)
                    lead_run.font.bold = bool(bold_prefix)

                    typed_run = None
                    plain_segment = plain_prefix + typed_text
                    if plain_segment:
                        if occ.run_start + 1 <= occ.run_end:
                            typed_run = runs[occ.run_start + 1]
                        else:
                            typed_run = paragraph.add_run("")
                            lead_run._element.addnext(typed_run._element)

                        typed_run.text = plain_segment
                        typed_run.font.color.rgb = RGBColor(0x00, 0x00, 0x00)
                        typed_run.font.bold = False

                    clear_start = occ.run_start + 2 if plain_segment else occ.run_start + 1
                    for idx in range(clear_start, occ.run_end + 1):
                        runs[idx].text = ""
                else:
                    lead_run.text = target_text
                    lead_run.font.color.rgb = RGBColor(0x00, 0x00, 0x00)
                    if force_plain:
                        lead_run.font.bold = False
                    for idx in range(occ.run_start + 1, occ.run_end + 1):
                        runs[idx].text = ""
                        if force_plain:
                            runs[idx].font.bold = False
                replaced_occurrences += 1

        for legacy_values in LEGACY_LITERAL_GROUPS:
            replacement_value = self._legacy_group_replacement_value(fields, value_map, legacy_values)
            if not replacement_value:
                continue
            for source_text in legacy_values:
                replaced_occurrences += self._replace_literal_text_across_document(
                    doc,
                    source_text=source_text,
                    replacement_value=replacement_value,
                )

        # Restructure measurement blocks (delete M02 for count=1, clone for count>2)
        # Must run after field replacement so paragraph indices remain valid during replacement
        cloned_blocks = self._measurement_block_manager.apply_blocks(doc, block_info, request.measurement_count)

        # Apply per-measurement values to cloned blocks (measurements 3+)
        if cloned_blocks and len(request.measurement_entry_final_values) >= 2:
            self._apply_cloned_block_values(doc, cloned_blocks, request.measurement_entry_final_values)

        warnings: list[str] = []
        pdf_export_available = self.pdf_export_available()
        dps_enabled = bool(request.switch_values.get("dps_text", False))

        needs_page_count_literal = self._document_contains_page_count_literal(doc)
        if (page_count_fields or needs_page_count_literal) and pdf_export_available:
            doc.save(copied_path)
            page_count_source = copied_path
            temp_dir = None
            if not dps_enabled:
                temp_dir = tempfile.TemporaryDirectory(prefix="engelinc_documentos_dps_pagecount_")
                page_count_source = Path(temp_dir.name) / copied_path.name
                shutil.copy2(copied_path, page_count_source)
                temp_doc = Document(page_count_source)
                self._apply_dps_conclusion(temp_doc, enabled=False)
                temp_doc.save(page_count_source)

            page_count, warning = self._calculate_doc_page_count(page_count_source)
            if warning:
                warnings.append(warning)
            if page_count is not None:
                replaced_occurrences += self._replace_page_count_literals(doc, page_count)

            if temp_dir is not None:
                temp_dir.cleanup()
        elif page_count_fields or needs_page_count_literal:
            warnings.append(self.pdf_unavailable_message())

        logo_replaced = False
        if request.replacement_logo_path:
            logo_replaced = self._image_replacer.replace_left_logo(
                doc,
                analysis.logo_targets,
                request.replacement_logo_path,
            )
        elif request.restore_default_logo:
            logo_replaced = self._image_replacer.restore_left_logo(
                doc,
                analysis.template_path,
                analysis.logo_targets,
            )
        else:
            logo_replaced = self._image_replacer.clear_left_logo(
                doc,
                analysis.logo_targets,
            )

        climate_chart_targets = [t for t in analysis.body_image_targets if t.purpose == "climate_chart"]
        if request.replacement_chart_paths:
            body_children = list(doc.element.body)
            rel_attr = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"
            a_blip = "{http://schemas.openxmlformats.org/drawingml/2006/main}blip"

            def _range_for_elements(elems: list) -> tuple[int, int] | None:
                idxs = [i for i, elem in enumerate(body_children) if any(elem is e for e in elems)]
                if not idxs:
                    return None
                return min(idxs), max(idxs)

            m01_range = _range_for_elements(list(block_info.get("m01_elements", [])))
            m02_range = _range_for_elements(list(block_info.get("m02_elements", [])))

            replaced_chart = False
            for target in climate_chart_targets:
                slot = 0
                if m02_range is not None and m02_range[0] <= target.paragraph_index <= m02_range[1]:
                    slot = 1
                elif m01_range is not None and m01_range[0] <= target.paragraph_index <= m01_range[1]:
                    slot = 0

                chart_path = request.replacement_chart_paths[slot] if slot < len(request.replacement_chart_paths) else None
                if chart_path is None:
                    self._image_replacer.clear_body_image_by_rel_id(doc, target.rel_id)
                    continue

                replaced = self._image_replacer.replace_body_image_by_rel_id(
                    doc,
                    target.rel_id,
                    chart_path,
                )
                replaced_chart = replaced_chart or replaced

            # Apply per-measurement chart image to cloned blocks (M03+)
            m02_chart_rel_ids = {
                t.rel_id
                for t in climate_chart_targets
                if m02_range is not None and m02_range[0] <= t.paragraph_index <= m02_range[1]
            }
            if cloned_blocks and m02_chart_rel_ids:
                for measurement_num, elements in cloned_blocks.items():
                    slot = measurement_num - 1
                    chart_path = (
                        request.replacement_chart_paths[slot]
                        if slot < len(request.replacement_chart_paths)
                        else None
                    )
                    for elem in elements:
                        for blip in elem.iter(a_blip):
                            rid = blip.get(rel_attr)
                            if rid not in m02_chart_rel_ids:
                                continue
                            replaced = self._image_replacer.replace_body_image_for_blip(
                                doc,
                                blip,
                                chart_path,
                            )
                            replaced_chart = replaced_chart or replaced

            if not replaced_chart and climate_chart_targets:
                LOGGER.warning("No climate chart target was replaced from replacement_chart_paths")
        elif request.replacement_chart_path:
            replaced_chart = False
            for target in climate_chart_targets:
                replaced = self._image_replacer.replace_body_image_by_rel_id(
                    doc,
                    target.rel_id,
                    request.replacement_chart_path,
                )
                replaced_chart = replaced_chart or replaced
            if not replaced_chart:
                LOGGER.warning("No climate chart target was replaced")
        else:
            for target in climate_chart_targets:
                self._image_replacer.clear_body_image_by_rel_id(doc, target.rel_id)

        croqui_targets = tuple(target for target in analysis.body_image_targets if target.purpose == "croqui")
        if request.replacement_croqui_path:
            replaced_croqui = False
            for target in croqui_targets:
                replaced = self._image_replacer.replace_body_image_by_rel_id(
                    doc,
                    target.rel_id,
                    request.replacement_croqui_path,
                )
                replaced_croqui = replaced_croqui or replaced
            if not replaced_croqui:
                LOGGER.warning("No croqui target was replaced")
        else:
            for target in croqui_targets:
                self._image_replacer.clear_body_image_by_rel_id(doc, target.rel_id)

        self._apply_photo_records_gallery(doc, request.photo_records)

        self._apply_dps_conclusion(doc, enabled=dps_enabled)
        if pdf_export_available:
            toc_warning = self._update_measurements_toc(doc, copied_path, request.measurement_count)
            if toc_warning:
                warnings.append(toc_warning)
            toc_pages_warning = self._update_index_page_numbers(doc, copied_path)
            if toc_pages_warning:
                warnings.append(toc_pages_warning)
        else:
            toc_entries = self._collect_index_entries(doc)
            if request.measurement_count > 0 or toc_entries:
                warnings.append(self.pdf_unavailable_message())
        self._force_black_for_numbered_paragraphs(doc)
        doc.save(copied_path)

        output_pdf: Path | None = None
        if request.export_pdf and pdf_export_available:
            pdf_path = copied_path.with_suffix(".pdf")
            ok, warning = self._pdf_exporter.export(copied_path, pdf_path)
            if ok:
                output_pdf = pdf_path
            elif warning:
                warnings.append(warning)
        elif request.export_pdf:
            warnings.append(self.pdf_unavailable_message())

        warnings = list(dict.fromkeys(warnings))

        LOGGER.info(
            "Generated output document at %s with %s fields and %s occurrences replaced",
            copied_path,
            replaced_fields,
            replaced_occurrences,
        )

        return GenerationResult(
            docx_path=copied_path,
            pdf_path=output_pdf,
            replaced_fields=replaced_fields,
            replaced_occurrences=replaced_occurrences,
            logo_replaced=logo_replaced,
            warnings=tuple(warnings),
        )

    def _build_value_map(
        self,
        fields: tuple[EditableField, ...],
        input_values: dict[str, str],
        linked_groups: dict[str, bool],
    ) -> dict[str, str]:
        group_first_value: dict[str, str] = {}
        field_values: dict[str, str] = {}

        for field in fields:
            value = input_values.get(field.field_id, field.value)
            is_linked = linked_groups.get(field.linked_group_id, True)
            if is_linked:
                value = group_first_value.setdefault(field.linked_group_id, value)
            field_values[field.field_id] = value

        return field_values

    def _apply_dps_conclusion(self, doc: Document, *, enabled: bool) -> None:
        target_paragraphs = [
            paragraph
            for paragraph in list(doc.paragraphs)
            if self._is_dps_paragraph(paragraph.text)
        ]

        for paragraph in target_paragraphs:
            if enabled:
                for run in paragraph.runs:
                    run.font.color.rgb = RGBColor(0x00, 0x00, 0x00)
                    run.font.highlight_color = None
                continue
            self._remove_paragraph(paragraph)

    def _is_dps_paragraph(self, text: str) -> bool:
        normalized = self._normalized_for_match(text)
        return "recomendavel a instalacao de dps" in normalized

    def _normalized_for_match(self, text: str) -> str:
        base = unicodedata.normalize("NFKD", text or "")
        base = "".join(ch for ch in base if not unicodedata.combining(ch))
        return " ".join(base.casefold().split())

    def _remove_paragraph(self, paragraph) -> None:
        element = paragraph._element
        parent = element.getparent()
        if parent is not None:
            parent.remove(element)

    def _legacy_group_replacement_value(
        self,
        fields: tuple[EditableField, ...],
        value_map: dict[str, str],
        legacy_values: tuple[str, ...],
    ) -> str | None:
        normalized_legacy_values = {
            self._normalized_for_match(value)
            for value in legacy_values
            if value.strip()
        }
        candidates = [
            field
            for field in fields
            if self._normalized_for_match(field.value) in normalized_legacy_values
        ]
        if not candidates:
            return None

        selected = max(candidates, key=lambda field: field.occurrence_count)
        value = value_map.get(selected.field_id, selected.value).strip()
        return value or None

    def _replace_literal_text_across_document(
        self,
        doc: Document,
        *,
        source_text: str,
        replacement_value: str,
    ) -> int:
        if not source_text.strip() or not replacement_value.strip():
            return 0

        pattern = self._literal_text_pattern(source_text)
        replaced = 0

        for _location, paragraph in iter_story_paragraphs(doc=doc):
            runs = paragraph.runs
            if not runs:
                continue

            full_text = ""
            run_spans: list[tuple[int, int, int]] = []
            cursor = 0
            for idx, run in enumerate(runs):
                text = run.text or ""
                start = cursor
                cursor += len(text)
                full_text += text
                run_spans.append((idx, start, cursor))

            matches = list(pattern.finditer(full_text))
            if not matches:
                continue

            for match in reversed(matches):
                if self._replace_match_in_runs(
                    runs,
                    run_spans,
                    start_char=match.start(),
                    end_char=match.end(),
                    replacement_value=replacement_value,
                    original_text=match.group(0),
                ):
                    replaced += 1

        return replaced

    def _literal_text_pattern(self, source_text: str) -> re.Pattern[str]:
        parts = [re.escape(part) for part in source_text.split() if part.strip()]
        if not parts:
            return re.compile(r"$^")
        return re.compile(r"\b" + r"\s+".join(parts) + r"\b", flags=re.IGNORECASE)

    def _replace_match_in_runs(
        self,
        runs,
        run_spans: list[tuple[int, int, int]],
        *,
        start_char: int,
        end_char: int,
        replacement_value: str,
        original_text: str,
    ) -> bool:
        if start_char >= end_char:
            return False

        start_run_info = self._run_span_for_char(run_spans, start_char)
        end_run_info = self._run_span_for_char(run_spans, end_char - 1)
        if start_run_info is None or end_run_info is None:
            return False

        start_run_idx, start_run_start, _start_run_end = start_run_info
        end_run_idx, end_run_start, _end_run_end = end_run_info
        adapted = self._adapt_text_for_occurrence(replacement_value, original_text)

        start_offset = start_char - start_run_start
        end_offset = end_char - end_run_start

        if start_run_idx == end_run_idx:
            current_text = runs[start_run_idx].text or ""
            prefix = current_text[:start_offset]
            suffix = current_text[end_offset:]
            runs[start_run_idx].text = prefix + adapted + suffix
            runs[start_run_idx].font.color.rgb = RGBColor(0x00, 0x00, 0x00)
            runs[start_run_idx].font.highlight_color = None
            return True

        start_text = runs[start_run_idx].text or ""
        end_text = runs[end_run_idx].text or ""
        prefix = start_text[:start_offset]
        suffix = end_text[end_offset:]

        runs[start_run_idx].text = prefix + adapted
        runs[start_run_idx].font.color.rgb = RGBColor(0x00, 0x00, 0x00)
        runs[start_run_idx].font.highlight_color = None

        for idx in range(start_run_idx + 1, end_run_idx):
            runs[idx].text = ""

        runs[end_run_idx].text = suffix
        return True

    def _run_span_for_char(
        self,
        run_spans: list[tuple[int, int, int]],
        char_position: int,
    ) -> tuple[int, int, int] | None:
        for run_index, start, end in run_spans:
            if start <= char_position < end:
                return run_index, start, end
        return None

    def _adapt_text_for_occurrence(self, new_value: str, original_value: str) -> str:
        target = new_value

        letters = [ch for ch in original_value if ch.isalpha()]
        if letters:
            upper_ratio = sum(1 for ch in letters if ch.isupper()) / len(letters)
            if upper_ratio >= 0.85:
                target = target.upper()

        original_suffix_match = re.search(r"([\.,;:!?])\s*$", original_value)
        if original_suffix_match:
            suffix = original_suffix_match.group(1)
            target = target.rstrip(" ")
            if not target.endswith(suffix):
                target = target.rstrip(".,;:!?") + suffix

        if original_value.startswith(" ") and not target.startswith(" "):
            target = " " + target

        return target

    def _calculate_doc_page_count(self, docx_path: Path) -> tuple[int | None, str | None]:
        with tempfile.TemporaryDirectory(prefix="engelinc_documentos_pagecount_") as tmp:
            temp_pdf = Path(tmp) / "page_count_probe.pdf"
            ok, warning = self._pdf_exporter.export(docx_path, temp_pdf)
            if not ok or not temp_pdf.exists():
                return None, warning

            try:
                from pypdf import PdfReader  # type: ignore

                reader = PdfReader(str(temp_pdf))
                return len(reader.pages), None
            except Exception as exc:
                return None, f"Falha ao contar páginas do PDF: {exc}"

    def _render_page_count_text(self, original_text: str, page_count: int) -> str:
        replaced = re.sub(
            r"\b\d{1,3}\s+folhas?\b",
            f"{page_count} folhas",
            original_text,
            flags=re.IGNORECASE,
        )
        if replaced != original_text:
            return replaced
        return f"{page_count} folhas"

    def _document_contains_page_count_literal(self, doc: Document) -> bool:
        pattern = re.compile(r"\b\d{1,3}\s+folhas?\b", flags=re.IGNORECASE)
        for _location, paragraph in iter_story_paragraphs(doc=doc):
            if pattern.search(paragraph.text or ""):
                return True
        return False

    def _replace_page_count_literals(self, doc: Document, page_count: int) -> int:
        pattern = re.compile(r"\b\d{1,3}\s+folhas?\b", flags=re.IGNORECASE)
        replacement_value = f"{page_count} folhas"
        replaced = 0

        for _location, paragraph in iter_story_paragraphs(doc=doc):
            runs = paragraph.runs
            if not runs:
                continue

            full_text = ""
            run_spans: list[tuple[int, int, int]] = []
            cursor = 0
            for idx, run in enumerate(runs):
                text = run.text or ""
                start = cursor
                cursor += len(text)
                full_text += text
                run_spans.append((idx, start, cursor))

            matches = list(pattern.finditer(full_text))
            if not matches:
                continue

            for match in reversed(matches):
                if self._replace_match_in_runs(
                    runs,
                    run_spans,
                    start_char=match.start(),
                    end_char=match.end(),
                    replacement_value=replacement_value,
                    original_text=match.group(0),
                ):
                    replaced += 1

        return replaced

    def _update_measurements_toc(self, doc: Document, docx_path: Path, measurement_count: int) -> str | None:
        if measurement_count < 1:
            return None

        toc_entries = [
            p for p in doc.paragraphs
            if re.search(r"^\s*5\.2\.\d+", (p.text or "").strip())
        ]
        if not toc_entries:
            return None

        while len(toc_entries) < measurement_count:
            clone = copy.deepcopy(toc_entries[-1]._element)
            toc_entries[-1]._element.addnext(clone)
            toc_entries.append(Paragraph(clone, toc_entries[-1]._parent))

        for extra in toc_entries[measurement_count:]:
            self._remove_paragraph(extra)

        titles = self._extract_measurement_titles(doc, measurement_count)

        page_numbers, warning = self._extract_measurement_pages(doc, docx_path, titles)

        for idx in range(min(measurement_count, len(toc_entries), len(titles))):
            page = page_numbers[idx] if idx < len(page_numbers) and page_numbers[idx] is not None else "?"
            title = titles[idx].strip()
            line = self._format_measurements_toc_line(idx + 1, title, page)
            toc_entries[idx].text = line

        return warning

    def _extract_measurement_titles(self, doc: Document, measurement_count: int) -> list[str]:
        by_number: dict[int, str] = {}

        for p in doc.paragraphs:
            text = " ".join((p.text or "").split()).strip()
            if not text:
                continue
            if re.search(r"\.{5,}\s*\d+\s*$", text):
                continue
            match = re.search(r"Medi[çc][aã]o\s*0*(\d+)\s*$", text, flags=re.IGNORECASE)
            if not match:
                continue
            if not re.search(r"[–-]\s*Medi[çc][aã]o\s*0*\d+\s*$", text, flags=re.IGNORECASE):
                continue
            number = int(match.group(1))
            if number < 1 or number > measurement_count or number in by_number:
                continue
            clean = re.sub(r"^\d+(?:\.\d+){1,4}\s*", "", text).strip()
            by_number[number] = clean.upper()

        return [by_number.get(i, "") for i in range(1, measurement_count + 1)]

    def _format_measurements_toc_line(self, item_number: int, title: str, page: int | str) -> str:
        prefix = f"5.2.{item_number}"
        return f"{prefix}\t{title.strip()}\t{page}"

    def _extract_measurement_pages(
        self,
        doc: Document,
        docx_path: Path,
        titles: list[str],
    ) -> tuple[list[int | None], str | None]:
        with tempfile.TemporaryDirectory(prefix="engelinc_documentos_toc_pages_") as tmp:
            temp_docx = Path(tmp) / docx_path.name
            temp_pdf = Path(tmp) / "toc_probe.pdf"
            doc.save(temp_docx)

            ok, warning = self._pdf_exporter.export(temp_docx, temp_pdf)
            if not ok or not temp_pdf.exists():
                return [None] * len(titles), warning

            try:
                from pypdf import PdfReader  # type: ignore

                reader = PdfReader(str(temp_pdf))
                page_texts = [self._normalized_for_match(page.extract_text() or "") for page in reader.pages]

                # Detect where the TOC/index section ends so we skip it
                # when searching for measurement headings.
                toc_entries = self._collect_index_entries(doc)
                toc_last_page = self._detect_toc_last_page(page_texts, toc_entries) if toc_entries else 0

                pages: list[int | None] = []
                for idx, title in enumerate(titles, start=1):
                    title_norm = self._normalized_for_match(title)
                    key = f"medicao {idx:02d}"
                    found: int | None = None
                    # Search only AFTER the TOC pages to avoid matching
                    # the measurement text inside the table of contents.
                    for page_idx in range(toc_last_page, len(page_texts)):
                        text = page_texts[page_idx]
                        if title_norm in text or key in text:
                            found = page_idx + 1  # 1-based
                            break
                    pages.append(found)

                return pages, None
            except Exception as exc:
                return [None] * len(titles), f"Falha ao calcular páginas do índice de medições: {exc}"

    def _update_index_page_numbers(self, doc: Document, docx_path: Path) -> str | None:
        toc_entries = self._collect_index_entries(doc)
        if not toc_entries:
            return None

        with tempfile.TemporaryDirectory(prefix="engelinc_documentos_toc_all_pages_") as tmp:
            temp_docx = Path(tmp) / docx_path.name
            temp_pdf = Path(tmp) / "toc_all_probe.pdf"
            doc.save(temp_docx)

            ok, warning = self._pdf_exporter.export(temp_docx, temp_pdf)
            if not ok or not temp_pdf.exists():
                return warning

            try:
                from pypdf import PdfReader  # type: ignore

                reader = PdfReader(str(temp_pdf))
                page_texts = [self._normalized_for_match(page.extract_text() or "") for page in reader.pages]
                toc_last_page = self._detect_toc_last_page(page_texts, toc_entries)

                for paragraph, entry_text in toc_entries:
                    candidates = self._toc_search_candidates(entry_text)
                    if not candidates:
                        continue

                    page = self._find_entry_page(page_texts, candidates, toc_last_page)
                    if page is None:
                        continue
                    self._set_toc_paragraph_page(paragraph, page)

                return None
            except Exception as exc:
                return f"Falha ao atualizar páginas do índice: {exc}"

    def _collect_index_entries(self, doc: Document) -> list[tuple[object, str]]:
        entries: list[tuple[object, str]] = []
        start_idx: int | None = None

        for idx, paragraph in enumerate(doc.paragraphs):
            if self._normalized_for_match(paragraph.text) == "indice":
                start_idx = idx
                break

        if start_idx is None:
            return entries

        started = False
        for paragraph in doc.paragraphs[start_idx + 1 :]:
            raw = (paragraph.text or "").strip()
            if not raw:
                if started:
                    continue
                continue

            if not self._looks_like_toc_entry(raw):
                if started:
                    break
                continue

            started = True
            entry_text = self._toc_text_without_page(raw)
            if entry_text:
                entries.append((paragraph, entry_text))

        return entries

    def _looks_like_toc_entry(self, text: str) -> bool:
        if re.search(r"\.{3,}\s*[\d?]+\s*$", text):
            return True
        if re.search(r"^\s*\d+(?:\.\d+)*\.?\s+.+\s+[\d?]+\s*$", text):
            return True
        if "\t" in text and re.search(r"\t[\d?]+\s*$", text):
            return True
        if re.search(r"^[A-ZÁÉÍÓÚÂÊÔÃÕÇ\d\-– ]+\.{3,}\s*[\d?]+\s*$", text):
            return True
        return False

    def _toc_text_without_page(self, text: str) -> str:
        cleaned = re.sub(r"\s+[\d?]+\s*$", "", text).rstrip()
        if "\t" in cleaned:
            parts = [part.strip() for part in cleaned.split("\t") if part.strip()]
            if len(parts) >= 2:
                return " ".join(parts)
            return cleaned.strip()
        cleaned = re.sub(r"\.{3,}\s*$", "", cleaned).rstrip(" .")
        return " ".join(cleaned.split()).strip()

    def _toc_search_candidates(self, entry_text: str) -> list[str]:
        text = " ".join(entry_text.split()).strip()
        if not text:
            return []

        candidates = [self._normalized_for_match(text)]
        no_prefix = re.sub(r"^\d+(?:\.\d+)*\.?\s*", "", text).strip()
        if no_prefix:
            candidates.append(self._normalized_for_match(no_prefix))

        if " - " in no_prefix or " – " in no_prefix:
            left = re.split(r"\s+[\-–]\s+", no_prefix, maxsplit=1)[0].strip()
            right = re.split(r"\s+[\-–]\s+", no_prefix, maxsplit=1)[-1].strip()
            if left:
                candidates.append(self._normalized_for_match(left))
            if right:
                candidates.append(self._normalized_for_match(right))

        deduped: list[str] = []
        for item in candidates:
            if item and item not in deduped:
                deduped.append(item)
        return deduped

    def _detect_toc_last_page(
        self,
        page_texts: list[str],
        toc_entries: list[tuple[object, str]],
    ) -> int:
        entry_tokens: list[str] = []
        for _paragraph, entry_text in toc_entries:
            token = self._normalized_for_match(re.sub(r"^\d+(?:\.\d+)*\.?\s*", "", entry_text)).strip()
            if token:
                entry_tokens.append(token)
            if len(entry_tokens) >= 10:
                break

        toc_last = 0
        for idx, page_text in enumerate(page_texts, start=1):
            score = 0
            for token in entry_tokens:
                key = token[: min(40, len(token))]
                if key and key in page_text:
                    score += 1
            if score >= 3:
                toc_last = idx
        return toc_last

    def _find_entry_page(self, page_texts: list[str], candidates: list[str], toc_last_page: int) -> int | None:
        start_idx = max(toc_last_page, 0)
        for page_idx in range(start_idx, len(page_texts)):
            text = page_texts[page_idx]
            for candidate in candidates:
                if len(candidate) < 4:
                    continue
                if candidate in text:
                    return page_idx + 1
        return None

    def _set_toc_paragraph_page(self, paragraph, page: int) -> None:
        text = paragraph.text or ""
        page_str = str(page)

        if re.search(r"\.{3,}\s*[\d?]+\s*$", text):
            updated = re.sub(r"(\.{3,}\s*)[\d?]+\s*$", rf"\g<1>{page_str}", text)
            paragraph.text = updated
            return

        if "\t" in text and re.search(r"\t[\d?]+\s*$", text):
            updated = re.sub(r"\t[\d?]+\s*$", f"\t{page_str}", text)
            paragraph.text = updated
            return

        if re.search(r"\s+[\d?]+\s*$", text):
            updated = re.sub(r"\s+[\d?]+\s*$", f" {page_str}", text)
            paragraph.text = updated

    # ── Cloned-block value injection ──────────────────────────────────────

    def _apply_cloned_block_values(
        self,
        doc: Document,
        cloned_blocks: dict[int, list],
        entry_values: list[dict[str, str]],
    ) -> None:
        """Replace M02 user values in cloned blocks with measurement-N values.

        Each cloned block was deep-copied from the *post-replacement* M02
        elements.  ``entry_values[1]`` contains M02's final values;
        ``entry_values[n-1]`` contains measurement *n*'s final values.

        Strategy: for each field, find M02's final value text in the clone
        and replace it with measurement N's final value.  Measurement numbers
        (``Medição XX``) are already updated by the block manager.
        """
        m02_vals = entry_values[1] if len(entry_values) > 1 else {}

        def build_pattern(source_text: str) -> re.Pattern[str] | None:
            text = source_text.strip()
            if not text:
                return None

            masked = re.sub(
                r"Medi[çc][aã]o\s+0*\d+",
                "__MEASUREMENT_NUMBER__",
                text,
                flags=re.IGNORECASE,
            )
            if masked == text:
                return None

            pattern = re.escape(masked).replace(
                re.escape("__MEASUREMENT_NUMBER__"),
                r"Medi[çc][aã]o\s+0*\d+",
            )
            return re.compile(pattern, flags=re.IGNORECASE)

        def replace_in_block(source_text: str, target_text: str) -> None:
            if not source_text.strip() or not target_text.strip():
                return
            exact_pattern = re.compile(re.escape(source_text), flags=re.IGNORECASE)
            flexible_pattern = build_pattern(source_text)
            for elements in cloned_blocks.values():
                for elem in elements:
                    for t_elem in elem.iter(_w("t")):
                        if not t_elem.text:
                            continue
                        updated = t_elem.text
                        if exact_pattern.search(updated):
                            updated = exact_pattern.sub(target_text, updated)
                        elif flexible_pattern is not None and flexible_pattern.search(updated):
                            updated = flexible_pattern.sub(target_text, updated)
                        if updated != t_elem.text:
                            t_elem.text = updated

        for measurement_num, elements in cloned_blocks.items():
            entry_idx = measurement_num - 1
            if entry_idx >= len(entry_values):
                continue
            target_vals = entry_values[entry_idx]

            # Replace longer values first to avoid partial overlaps.
            replacements: list[tuple[str, str]] = []
            for field_id, m02_val in m02_vals.items():
                new_val = target_vals.get(field_id, m02_val)
                if m02_val and m02_val != new_val:
                    replacements.append((m02_val, new_val))

            replacements.sort(key=lambda pair: len(pair[0]), reverse=True)

            for old_text, new_text in replacements:
                replace_in_block(old_text, new_text)

    def _force_black_for_numbered_paragraphs(self, doc: Document) -> None:
        """Force black color on list-numbered paragraphs (e.g. 5.1, 5.2, ...)."""
        body = doc.element.body
        for elem in body.iter(_w("p")):
            ppr = elem.find(_w("pPr"))
            if ppr is None:
                continue
            if ppr.find(_w("numPr")) is None:
                continue

            # Paragraph-level run properties influence list number rendering.
            rpr = ppr.find(_w("rPr"))
            if rpr is None:
                rpr = elem.makeelement(_w("rPr"), {})
                ppr.append(rpr)

            color_elem = rpr.find(_w("color"))
            if color_elem is None:
                color_elem = elem.makeelement(_w("color"), {})
                rpr.append(color_elem)
            color_elem.set(_w("val"), "000000")

            # Also normalize explicit run colors inside the paragraph.
            for run_elem in elem.findall(_w("r")):
                run_rpr = run_elem.find(_w("rPr"))
                if run_rpr is None:
                    continue
                run_color = run_rpr.find(_w("color"))
                if run_color is None:
                    continue
                run_color.set(_w("val"), "000000")

    def _apply_photo_records_gallery(self, doc: Document, photo_records: list[dict[str, str]]) -> None:
        """Replace photo gallery table with user-provided images.
        
        The template has a table after "REGISTRO FOTOGRÁFICO" with:
        - 2 columns per row
        - Alternating rows: image rows (with blips) and caption rows (with "Imagem XX" text)
        - Can hold 3 images per page (row 0-1: 2 images, row 2-3: 1 image)
        
        For multiple pages, we clone the template table and populate each.
        """
        # Find the REGISTRO FOTOGRÁFICO section and its table
        body_children = list(doc.element.body)
        registro_idx: int | None = None
        
        # Find the last "REGISTRO FOTOGRÁFICO" paragraph (skip table of contents)
        for idx in range(len(body_children) - 1, -1, -1):
            elem = body_children[idx]
            if elem.tag != _w("p"):
                continue
            text = "".join(t.text or "" for t in elem.iter(_w("t"))).strip()
            if re.search(r"REGISTRO\s+FOTOGR[ÁA]FICO", text, flags=re.IGNORECASE):
                registro_idx = idx
                break
        
        if registro_idx is None:
            LOGGER.warning("Could not find 'REGISTRO FOTOGRÁFICO' section")
            return
        
        # The template table should be the first table after the heading
        template_table = None
        for idx in range(registro_idx + 1, len(body_children)):
            elem = body_children[idx]
            if elem.tag == _w("tbl"):
                template_table = elem
                break
            elif elem.tag == _w("p"):
                # Stop searching if we hit another major section
                text = "".join(t.text or "" for t in elem.iter(_w("t"))).strip()
                if re.match(r"^\d+(?:\.\d+)*\.?\s+", text) and "CONCLUS" in text.upper():
                    break
        
        if template_table is None:
            LOGGER.warning("Could not find photo gallery table after 'REGISTRO FOTOGRÁFICO'")
            return

        # Keep the base photo table with only the first page block (3 photos).
        # Some templates already contain additional rows (e.g., Imagem 05/06/07)
        # inside this same table; trimming avoids leaking old template photos.
        self._trim_photo_gallery_table_to_first_page(template_table)

        gallery_tables: list[object] = [template_table]
        for elem in body_children[body_children.index(template_table) + 1 :]:
            if elem.tag == _w("tbl"):
                gallery_tables.append(elem)
                continue
            if elem.tag == _w("p"):
                text = "".join(t.text or "" for t in elem.iter(_w("t"))).strip()
                if re.match(r"^\d+(?:\.\d+)*\.?\s+", text):
                    break
        
        # Filter to non-empty records
        non_empty_records = [
            record
            for record in photo_records
            if str(record.get("photo_path", "")).strip() or str(record.get("description", "")).strip()
        ]
        total_records = len(non_empty_records)
        
        if total_records == 0:
            # Keep only the base page and clear it.
            while len(gallery_tables) > 1:
                extra_table = gallery_tables.pop()
                self._remove_gallery_table(extra_table)
            self._clear_photo_gallery_table(template_table)
            return
        
        # Calculate pages needed: 3 photos per page (2-1 layout typically)
        pages_needed = (total_records + 2) // 3
        
        # Keep only the number of tables/pages that is actually needed.
        # The template already includes an extra photo page in some documents,
        # so remove unused tables when the photo set fits on the first page.
        while len(gallery_tables) > pages_needed:
            extra_table = gallery_tables.pop()
            self._remove_gallery_table(extra_table)

        # Add extra pages only when there are more than 3 photos.
        insert_after = gallery_tables[-1]
        while len(gallery_tables) < pages_needed:
            cloned_table = copy.deepcopy(template_table)
            insert_after.addnext(cloned_table)
            insert_after = cloned_table
            gallery_tables.append(cloned_table)

        self._ensure_photo_gallery_page_breaks(gallery_tables)
        for table in gallery_tables:
            rows = list(table.iter(_w("tr")))
            if len(rows) >= 4:
                self._merge_photo_gallery_row_cells(rows[2])
                self._merge_photo_gallery_row_cells(rows[3])

        gallery_wrappers = self._gallery_table_wrappers(doc, gallery_tables)
        for table in gallery_wrappers:
            self._merge_gallery_wrapper_row(table, 2)
            self._merge_gallery_wrapper_row(table, 3)
        uniform_display_size = self._resolve_uniform_photo_display_size_for_tables(gallery_wrappers)
        
        # Populate each table with photos
        running_number = 1
        slot_specs = (
            (0, 0, 1, 0),
            (0, 1, 1, 1),
            (2, 0, 3, 0),
        )
        for table_idx, table in enumerate(gallery_wrappers):
            # Populate up to 3 slots per table (0-indexed: 0, 1, 2)
            for slot_idx, (image_row, image_col, caption_row, caption_col) in enumerate(slot_specs):
                rec_idx = table_idx * 3 + slot_idx
                
                if rec_idx < total_records:
                    record = non_empty_records[rec_idx]
                    photo_path_raw = str(record.get("photo_path", "")).strip()
                    desc = str(record.get("description", "")).strip()
                    photo_path = Path(photo_path_raw) if photo_path_raw else None
                    photo_number: int | None = running_number
                    running_number += 1
                else:
                    # Blank slot
                    photo_path = None
                    desc = ""
                    photo_number = None
                
                self._render_photo_gallery_slot(
                    table,
                    image_row=image_row,
                    image_col=image_col,
                    caption_row=caption_row,
                    caption_col=caption_col,
                    photo_number=photo_number,
                    photo_path=photo_path,
                    description=desc,
                    display_size_emu=uniform_display_size,
                )

    def _trim_photo_gallery_table_to_first_page(self, table) -> None:
        """Trim gallery table to its first page block (4 rows / 3 photo slots)."""
        rows = list(table.iter(_w("tr")))
        if len(rows) <= 4:
            return
        for row in rows[4:]:
            parent = row.getparent()
            if parent is not None:
                parent.remove(row)

    def _row_cells(self, row) -> list[object]:
        return [cell for cell in row if cell.tag == _w("tc")]

    def _merge_photo_gallery_row_cells(self, row) -> None:
        cells = self._row_cells(row)
        if len(cells) < 2:
            return

        lead_cell = cells[0]
        trailing_cell = cells[1]
        tc_pr = lead_cell.find(_w("tcPr"))
        if tc_pr is None:
            tc_pr = lead_cell.makeelement(_w("tcPr"), {})
            lead_cell.insert(0, tc_pr)

        lead_width = self._cell_width_twips(lead_cell)
        trailing_width = self._cell_width_twips(trailing_cell)
        grid_span = tc_pr.find(_w("gridSpan"))
        if grid_span is None:
            grid_span = lead_cell.makeelement(_w("gridSpan"), {})
            tc_pr.append(grid_span)
        grid_span.set(_w("val"), "2")

        tc_width = tc_pr.find(_w("tcW"))
        if tc_width is None:
            tc_width = lead_cell.makeelement(_w("tcW"), {})
            tc_pr.append(tc_width)
        if lead_width is not None and trailing_width is not None:
            tc_width.set(_w("w"), str(lead_width + trailing_width))
            tc_width.set(_w("type"), "dxa")

        parent = trailing_cell.getparent()
        if parent is not None:
            parent.remove(trailing_cell)

    def _find_photo_image_paragraph(self, cell) -> tuple[object | None, object | None]:
        a_blip = "{http://schemas.openxmlformats.org/drawingml/2006/main}blip"
        for para in cell.iter(_w("p")):
            blip = next((item for item in para.iter(a_blip)), None)
            if blip is not None:
                return para, blip
        return None, None

    def _gallery_table_wrappers(self, doc: Document, gallery_tables: list[object]) -> list[object]:
        wrapper_by_element = {table._tbl: table for table in doc.tables}
        return [wrapper_by_element[element] for element in gallery_tables if element in wrapper_by_element]

    def _merge_gallery_wrapper_row(self, table, row_idx: int) -> None:
        if row_idx >= len(table.rows):
            return
        row_cells = list(table.rows[row_idx]._tr.iter(_w("tc")))
        if len(row_cells) < 2:
            return
        table.cell(row_idx, 0).merge(table.cell(row_idx, 1))

    def _resolve_uniform_photo_display_size_for_tables(
        self,
        gallery_tables: list[object],
    ) -> tuple[int, int] | None:
        slot_specs = ((0, 0), (0, 1), (2, 0))
        sizes: list[tuple[int, int]] = []
        cell_widths: list[int] = []
        for table in gallery_tables[:1]:
            for row_idx, col_idx in slot_specs:
                image_cell = table.cell(row_idx, col_idx)
                image_paragraph, _blip = self._find_photo_image_paragraph(image_cell._tc)
                if image_paragraph is None:
                    continue
                size = self._image_display_size_emu(image_paragraph)
                if size is not None:
                    sizes.append(size)
                cell_width = self._cell_width_twips(image_cell._tc)
                if cell_width is not None:
                    cell_widths.append(cell_width)
        if not sizes:
            return None
        base_width_emu, base_height_emu = min(sizes, key=lambda item: item[0])
        target_width_emu = base_width_emu
        if cell_widths:
            max_width_twips = max(1200, min(cell_widths) - 2 * _PHOTO_COUNTER_MIN_GUTTER_TWIPS)
            target_width_emu = min(base_width_emu, max_width_twips * 635)
        target_height_emu = int(base_height_emu * target_width_emu / max(base_width_emu, 1))
        return target_width_emu, target_height_emu

    def _render_photo_gallery_slot(
        self,
        table,
        *,
        image_row: int,
        image_col: int,
        caption_row: int,
        caption_col: int,
        photo_number: int | None,
        photo_path: Path | None,
        description: str,
        display_size_emu: tuple[int, int] | None,
    ) -> None:
        image_cell = table.cell(image_row, image_col)
        caption_cell = table.cell(caption_row, caption_col)

        self._clear_cell_content(image_cell)
        self._clear_cell_content(caption_cell)

        counter_text = f"{photo_number}." if photo_number is not None else ""
        title_text = f"Imagem {photo_number}" if photo_number is not None else ""
        desc_text = f"({description})" if description else ""

        if display_size_emu is None:
            self._write_caption_cell(caption_cell, title_text, desc_text, 0, 0)
            return

        image_width_emu, image_height_emu = display_size_emu
        image_width_twips = max(1, int(round(image_width_emu / 635)))
        gutter_twips = max(_PHOTO_COUNTER_MIN_GUTTER_TWIPS, self._estimate_counter_width_twips(counter_text))
        cell_width_twips = self._cell_width_twips(image_cell._tc) or (image_width_twips + gutter_twips)
        total_width_twips = min(cell_width_twips, image_width_twips + gutter_twips)
        outer_left_indent_twips = max(0, (cell_width_twips - total_width_twips) // 2)
        outer_right_indent_twips = max(0, cell_width_twips - outer_left_indent_twips - total_width_twips)
        caption_left_indent_twips = outer_left_indent_twips + gutter_twips
        caption_right_indent_twips = outer_right_indent_twips

        if photo_path is not None:
            self._write_photo_cell_picture(
                image_cell,
                photo_path=photo_path,
                counter_text=counter_text,
                image_width_emu=image_width_emu,
                image_height_emu=image_height_emu,
                total_width_twips=total_width_twips,
            )
        else:
            image_cell.add_paragraph()

        self._write_caption_cell(
            caption_cell,
            title_text,
            desc_text,
            caption_left_indent_twips,
            caption_right_indent_twips,
        )

    def _write_photo_cell_picture(
        self,
        image_cell,
        *,
        photo_path: Path | None,
        counter_text: str,
        image_width_emu: int,
        image_height_emu: int,
        total_width_twips: int,
    ) -> None:
        if photo_path is None:
            image_cell.add_paragraph()
            return
        paragraph = image_cell.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        self._set_wrapper_paragraph_spacing(paragraph, before=0, after=0)
        total_width_emu = max(1, total_width_twips * 635)
        stream = self._build_photo_picture_stream(
            photo_path,
            image_width_emu=image_width_emu,
            image_height_emu=image_height_emu,
            total_width_emu=total_width_emu,
            counter_text=counter_text,
        )
        paragraph.add_run().add_picture(
            stream,
            width=Emu(total_width_emu),
            height=Emu(image_height_emu),
        )

    def _write_caption_cell(
        self,
        caption_cell,
        title_text: str,
        description_text: str,
        left_indent_twips: int,
        right_indent_twips: int,
    ) -> None:
        title_para = caption_cell.add_paragraph()
        title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        self._set_wrapper_paragraph_spacing(title_para, before=0, after=0)
        self._set_wrapper_paragraph_indent(title_para, left_indent_twips, right_indent_twips)
        if title_text:
            title_para.add_run(title_text)

        description_para = caption_cell.add_paragraph()
        description_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        self._set_wrapper_paragraph_spacing(description_para, before=0, after=0)
        self._set_wrapper_paragraph_indent(description_para, left_indent_twips, right_indent_twips)
        if description_text:
            description_para.add_run(description_text)

    def _clear_cell_content(self, cell) -> None:
        for child in list(cell._tc):
            if child.tag != _w("tcPr"):
                cell._tc.remove(child)

    def _set_wrapper_paragraph_spacing(self, paragraph, before: int, after: int) -> None:
        paragraph.paragraph_format.space_before = Pt(before)
        paragraph.paragraph_format.space_after = Pt(after)

    def _set_wrapper_paragraph_indent(self, paragraph, left_twips: int, right_twips: int) -> None:
        paragraph.paragraph_format.left_indent = Twips(left_twips)
        paragraph.paragraph_format.right_indent = Twips(right_twips)

    def _set_table_width_twips(self, table, width_twips: int) -> None:
        tbl_pr = table._tbl.tblPr
        tbl_w = tbl_pr.find(_w("tblW"))
        if tbl_w is None:
            tbl_w = table._tbl.makeelement(_w("tblW"), {})
            tbl_pr.insert(0, tbl_w)
        tbl_w.set(_w("type"), "dxa")
        tbl_w.set(_w("w"), str(max(1, width_twips)))

    def _set_table_indent_twips(self, table, indent_twips: int) -> None:
        tbl_pr = table._tbl.tblPr
        tbl_ind = tbl_pr.find(_w("tblInd"))
        if tbl_ind is None:
            tbl_ind = table._tbl.makeelement(_w("tblInd"), {})
            tbl_pr.append(tbl_ind)
        tbl_ind.set(_w("type"), "dxa")
        tbl_ind.set(_w("w"), str(max(0, indent_twips)))

    def _set_table_cell_width_twips(self, cell, width_twips: int) -> None:
        cell.width = Twips(max(1, width_twips))
        tc_pr = cell._tc.tcPr
        tc_w = tc_pr.find(_w("tcW"))
        if tc_w is None:
            tc_w = cell._tc.makeelement(_w("tcW"), {})
            tc_pr.append(tc_w)
        tc_w.set(_w("type"), "dxa")
        tc_w.set(_w("w"), str(max(1, width_twips)))

    def _set_table_grid_widths(self, table, widths_twips: list[int]) -> None:
        grid = table._tbl.tblGrid
        grid_cols = list(grid.iterchildren())
        for idx, width_twips in enumerate(widths_twips):
            if idx >= len(grid_cols):
                break
            grid_cols[idx].set(_w("w"), str(max(1, width_twips)))

    def _set_nested_table_borders_none(self, table) -> None:
        tbl_pr = table._tbl.tblPr
        borders = tbl_pr.find(_w("tblBorders"))
        if borders is None:
            borders = table._tbl.makeelement(_w("tblBorders"), {})
            tbl_pr.append(borders)
        for edge_name in ("top", "left", "bottom", "right", "insideH", "insideV"):
            edge = borders.find(_w(edge_name))
            if edge is None:
                edge = table._tbl.makeelement(_w(edge_name), {})
                borders.append(edge)
            edge.set(_w("val"), "nil")

    def _set_cell_margins_twips(
        self,
        cell,
        *,
        top: int,
        left: int,
        bottom: int,
        right: int,
    ) -> None:
        tc_pr = cell._tc.tcPr
        tc_mar = tc_pr.find(_w("tcMar"))
        if tc_mar is None:
            tc_mar = cell._tc.makeelement(_w("tcMar"), {})
            tc_pr.append(tc_mar)
        for edge_name, value in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
            edge = tc_mar.find(_w(edge_name))
            if edge is None:
                edge = cell._tc.makeelement(_w(edge_name), {})
                tc_mar.append(edge)
            edge.set(_w("w"), str(max(0, value)))
            edge.set(_w("type"), "dxa")

    def _build_photo_picture_stream(
        self,
        photo_path: Path,
        *,
        image_width_emu: int,
        image_height_emu: int,
        total_width_emu: int,
        counter_text: str,
    ) -> io.BytesIO:
        target_width_px = max(2, int(round(image_width_emu * 96 / 914400)))
        target_height_px = max(2, int(round(image_height_emu * 96 / 914400)))
        total_width_px = max(target_width_px, int(round(total_width_emu * 96 / 914400)))
        counter_width_px = max(0, total_width_px - target_width_px)
        suffix = photo_path.suffix.casefold()
        if suffix == ".svg":
            try:
                import cairosvg  # type: ignore
            except Exception as exc:
                raise RuntimeError(
                    "SVG upload requires cairosvg. Install with: pip install cairosvg"
                ) from exc
            png_bytes = cairosvg.svg2png(
                url=str(photo_path),
                output_width=target_width_px,
                output_height=target_height_px,
            )
            image = Image.open(io.BytesIO(png_bytes))
        else:
            image = Image.open(photo_path)

        with image:
            prepared = ImageOps.exif_transpose(image).convert("RGB")
            fitted = self._fit_photo_inside_canvas(prepared, target_width_px, target_height_px)
            composed = Image.new("RGB", (total_width_px, target_height_px), (255, 255, 255))
            composed.paste(fitted, (counter_width_px, 0))
            if counter_text and counter_width_px > 0:
                self._draw_photo_counter(
                    composed,
                    counter_text=counter_text,
                    counter_width_px=counter_width_px,
                    image_height_px=target_height_px,
                )
            output = io.BytesIO()
            composed.save(output, format="PNG")
            output.seek(0)
            return output

    def _draw_photo_counter(
        self,
        image: Image.Image,
        *,
        counter_text: str,
        counter_width_px: int,
        image_height_px: int,
    ) -> None:
        draw = ImageDraw.Draw(image)
        font_size = max(18, int(image_height_px * 0.08))
        font = None
        for candidate in (
            "DejaVuSans-Bold.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/Library/Fonts/Arial Bold.ttf",
        ):
            try:
                font = ImageFont.truetype(candidate, font_size)
                break
            except Exception:
                continue
        if font is None:
            font = ImageFont.load_default()
        bbox = draw.textbbox((0, 0), counter_text, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
        padding_x = max(2, int(counter_width_px * 0.04))
        padding_y = max(4, int(image_height_px * 0.04))
        x = max(0, counter_width_px - text_width - padding_x)
        y = padding_y
        draw.text((x, y), counter_text, fill=(0, 0, 0), font=font)

    def _fit_photo_inside_canvas(self, image: Image.Image, width_px: int, height_px: int) -> Image.Image:
        src_w, src_h = image.size
        scale = min(width_px / max(src_w, 1), height_px / max(src_h, 1))
        resized = image.resize(
            (
                max(1, int(round(src_w * scale))),
                max(1, int(round(src_h * scale))),
            ),
            Image.Resampling.LANCZOS,
        )
        canvas = Image.new("RGB", (width_px, height_px), (255, 255, 255))
        offset_x = (width_px - resized.width) // 2
        offset_y = (height_px - resized.height) // 2
        canvas.paste(resized, (offset_x, offset_y))
        return canvas

    def _set_paragraph_text(
        self,
        para,
        text: str,
        *,
        alignment: str,
        bold: bool = False,
        font_size_half_points: int | None = None,
    ) -> None:
        self._clear_paragraph_content(para)
        self._set_paragraph_alignment(para, alignment)
        self._set_paragraph_spacing(para, before=0, after=0)

        if not text:
            return

        run_elem = para.makeelement(_w("r"), {})
        rpr_elem = para.makeelement(_w("rPr"), {})
        color_elem = para.makeelement(_w("color"), {_w("val"): "000000"})
        rpr_elem.append(color_elem)
        if bold:
            rpr_elem.append(para.makeelement(_w("b"), {}))
        if font_size_half_points is not None:
            rpr_elem.append(para.makeelement(_w("sz"), {_w("val"): str(font_size_half_points)}))
        text_elem = para.makeelement(_w("t"), {})
        text_elem.text = text
        run_elem.append(rpr_elem)
        run_elem.append(text_elem)
        para.append(run_elem)

    def _clear_paragraph_content(self, para) -> None:
        for child in list(para):
            if child.tag != _w("pPr"):
                para.remove(child)

    def _set_paragraph_alignment(self, para, alignment: str) -> None:
        ppr = para.find(_w("pPr"))
        if ppr is None:
            ppr = para.makeelement(_w("pPr"), {})
            para.insert(0, ppr)

        num_pr = ppr.find(_w("numPr"))
        if num_pr is not None:
            ppr.remove(num_pr)

        jc = ppr.find(_w("jc"))
        if jc is None:
            jc = para.makeelement(_w("jc"), {})
            ppr.append(jc)
        jc.set(_w("val"), alignment)

    def _set_paragraph_spacing(self, para, *, before: int | None = None, after: int | None = None) -> None:
        ppr = para.find(_w("pPr"))
        if ppr is None:
            ppr = para.makeelement(_w("pPr"), {})
            para.insert(0, ppr)

        spacing = ppr.find(_w("spacing"))
        if spacing is None:
            spacing = para.makeelement(_w("spacing"), {})
            ppr.append(spacing)
        if before is not None:
            spacing.set(_w("before"), str(before))
        if after is not None:
            spacing.set(_w("after"), str(after))

    def _set_paragraph_indent(self, para, *, left: int | None = None, right: int | None = None) -> None:
        ppr = para.find(_w("pPr"))
        if ppr is None:
            ppr = para.makeelement(_w("pPr"), {})
            para.insert(0, ppr)

        ind = ppr.find(_w("ind"))
        if ind is None:
            ind = para.makeelement(_w("ind"), {})
            ppr.append(ind)
        if left is not None:
            ind.set(_w("left"), str(left))
        if right is not None:
            ind.set(_w("right"), str(right))

    def _photo_side_margin_twips(self, image_cell, image_paragraph) -> int:
        cell_width = self._cell_width_twips(image_cell)
        image_width = self._image_width_twips(image_paragraph)
        if cell_width is None or image_width is None:
            return 0
        return max(0, int((cell_width - image_width) / 2))

    def _cell_width_twips(self, cell) -> int | None:
        tc_pr = cell.find(_w("tcPr"))
        if tc_pr is None:
            return None
        tc_width = tc_pr.find(_w("tcW"))
        if tc_width is None:
            return None
        value = tc_width.get(_w("w"))
        if not value:
            return None
        try:
            return int(value)
        except ValueError:
            return None

    def _image_width_twips(self, para) -> int | None:
        extent = para.find(f".//{{{_WP_NS}}}extent")
        if extent is None:
            return None
        cx = extent.get("cx")
        if not cx:
            return None
        try:
            return int(int(cx) / 635)
        except ValueError:
            return None

    def _image_display_size_emu(self, para) -> tuple[int, int] | None:
        extent = para.find(f".//{{{_WP_NS}}}extent")
        if extent is None:
            return None
        cx = extent.get("cx")
        cy = extent.get("cy")
        if not cx or not cy:
            return None
        try:
            return int(cx), int(cy)
        except ValueError:
            return None

    def _set_image_display_size_emu(self, para, width_emu: int, height_emu: int) -> None:
        for element in para.iter():
            cx = element.get("cx")
            cy = element.get("cy")
            if cx is None or cy is None:
                continue
            element.set("cx", str(width_emu))
            element.set("cy", str(height_emu))

    def _estimate_counter_width_twips(self, counter_text: str) -> int:
        if not counter_text:
            return 0
        char_count = len(counter_text.strip())
        return max(_PHOTO_COUNTER_MIN_GUTTER_TWIPS, char_count * 110)

    def _ensure_photo_gallery_page_breaks(self, gallery_tables: list[object]) -> None:
        for table in gallery_tables[1:]:
            previous = table.getprevious()
            if previous is not None and previous.tag == _w("p") and self._is_page_break_paragraph(previous):
                continue
            paragraph = table.makeelement(_w("p"), {})
            run = table.makeelement(_w("r"), {})
            page_break = table.makeelement(_w("br"), {})
            page_break.set(_w("type"), "page")
            run.append(page_break)
            paragraph.append(run)
            table.addprevious(paragraph)

    def _is_page_break_paragraph(self, para) -> bool:
        breaks = list(para.iter(_w("br")))
        return any(item.get(_w("type")) == "page" for item in breaks)
    
    def _clear_photo_gallery_table(self, table) -> None:
        """Clear all images from a photo gallery table, leaving structure intact."""
        for cell in table.iter(_w("tc")):
            for child in list(cell):
                if child.tag != _w("tcPr"):
                    cell.remove(child)
            cell.append(table.makeelement(_w("p"), {}))

    def _remove_gallery_table(self, table) -> None:
        previous = table.getprevious()
        if previous is not None and previous.tag == _w("p") and self._is_page_break_paragraph(previous):
            parent = previous.getparent()
            if parent is not None:
                parent.remove(previous)
        parent = table.getparent()
        if parent is not None:
            parent.remove(table)
