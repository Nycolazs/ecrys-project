from __future__ import annotations

import hashlib
import logging
import re
from typing import Iterable
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.text.run import Run

from app.models.entities import BodyImageTarget, EditableOccurrence, LogoTarget, TemplateAnalysisResult
from app.services.docx_iterators import iter_story_paragraphs

LOGGER = logging.getLogger("engelinc_documentos.template_analyzer")


def normalize_fragment_text(value: str) -> str:
    compact = re.sub(r"\s+", " ", value).strip()
    return compact.casefold()


def _run_color_hex(run: Run) -> str | None:
    candidate_values: list[str] = []

    if run.font.color and run.font.color.rgb:
        candidate_values.append(str(run.font.color.rgb).upper())

    if run.style and run.style.font and run.style.font.color and run.style.font.color.rgb:
        candidate_values.append(str(run.style.font.color.rgb).upper())

    paragraph = getattr(run, "_parent", None)
    if paragraph is not None and getattr(paragraph, "style", None):
        p_style = paragraph.style
        if p_style and p_style.font and p_style.font.color and p_style.font.color.rgb:
            candidate_values.append(str(p_style.font.color.rgb).upper())

    color_nodes = run._element.xpath("./w:rPr/w:color")
    if color_nodes:
        val = color_nodes[0].get(qn("w:val"))
        if val:
            candidate_values.append(val.upper())

    for value in candidate_values:
        if value and value.lower() not in {"auto", "none"}:
            return value
    return None


def _is_red_dominant_hex(color_hex: str) -> bool:
    clean = color_hex.strip().lstrip("#")
    if len(clean) != 6 or not re.fullmatch(r"[0-9A-Fa-f]{6}", clean):
        return False
    red = int(clean[0:2], 16)
    green = int(clean[2:4], 16)
    blue = int(clean[4:6], 16)
    return red >= 110 and red > green * 1.35 and red > blue * 1.35


def _red_palette() -> Iterable[str]:
    return (
        "FF0000",
        "C00000",
        "9C0006",
        "A80000",
        "B22222",
        "CC0000",
    )


def is_red_run(run: Run) -> bool:
    color_hex = _run_color_hex(run)
    if color_hex is None:
        return False
    if color_hex in _red_palette():
        return True
    if color_hex.startswith("FF") and color_hex.endswith("0000"):
        return True
    if _is_red_dominant_hex(color_hex):
        return True
    return False


class TemplateAnalyzer:
    def analyze(self, template_path: Path) -> TemplateAnalysisResult:
        LOGGER.info("Analyzing template: %s", template_path)
        doc = Document(template_path)

        occurrences: list[EditableOccurrence] = []
        for location, paragraph in iter_story_paragraphs(doc=doc):
            if not paragraph.runs:
                continue
            runs = paragraph.runs
            group_start: int | None = None
            for idx, run in enumerate(runs):
                run_is_red = is_red_run(run)
                if run_is_red and group_start is None:
                    group_start = idx
                elif not run_is_red and group_start is not None:
                    maybe_occurrence = self._build_occurrence(location, runs, group_start, idx - 1)
                    if maybe_occurrence:
                        occurrences.append(maybe_occurrence)
                    group_start = None
            if group_start is not None:
                maybe_occurrence = self._build_occurrence(location, runs, group_start, len(runs) - 1)
                if maybe_occurrence:
                    occurrences.append(maybe_occurrence)

        occurrences.extend(self._detect_page_count_occurrences(doc))

        logo_targets = self._detect_header_logos(doc)
        body_targets = self._detect_body_image_targets(doc)
        static_summary = {
            "sections": str(len(doc.sections)),
            "body_paragraphs": str(len(doc.paragraphs)),
            "body_tables": str(len(doc.tables)),
            "detected_editable_occurrences": str(len(occurrences)),
            "detected_header_logo_targets": str(len(logo_targets)),
            "detected_body_image_targets": str(len(body_targets)),
        }

        LOGGER.info(
            "Analysis complete: %s editable occurrences, %s logo targets",
            len(occurrences),
            len(logo_targets),
        )

        return TemplateAnalysisResult(
            template_path=template_path,
            editable_occurrences=tuple(occurrences),
            logo_targets=tuple(logo_targets),
            body_image_targets=tuple(body_targets),
            static_summary=static_summary,
        )

    def _detect_page_count_occurrences(self, doc: Document) -> list[EditableOccurrence]:
        special: list[EditableOccurrence] = []
        seen_keys: set[str] = set()

        for location, paragraph in iter_story_paragraphs(doc=doc):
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

            for match in re.finditer(r"\b\d{1,3}\s+folhas?\b", full_text, flags=re.IGNORECASE):
                start_char, end_char = match.span()
                run_start = self._run_index_for_char(run_spans, start_char)
                run_end = self._run_index_for_char(run_spans, end_char - 1)
                if run_start is None or run_end is None:
                    continue

                captured = match.group(0)
                normalized = "{quantidade total de paginas} folhas"
                key = f"{location.key()}|{run_start}|{run_end}|{captured.casefold()}"
                if key in seen_keys:
                    continue
                seen_keys.add(key)

                occurrence_id = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
                special.append(
                    EditableOccurrence(
                        occurrence_id=occurrence_id,
                        location=location,
                        run_start=run_start,
                        run_end=run_end,
                        text=captured,
                        normalized_text=normalized,
                        color_hex="000000",
                    )
                )

        return special

    def _run_index_for_char(
        self,
        run_spans: list[tuple[int, int, int]],
        char_position: int,
    ) -> int | None:
        for run_index, start, end in run_spans:
            if start <= char_position < end:
                return run_index
        return None

    def _build_occurrence(self, location, runs, start: int, end: int) -> EditableOccurrence | None:
        text = "".join(runs[i].text for i in range(start, end + 1))
        if not text.strip():
            return None

        normalized = normalize_fragment_text(text)
        hash_source = f"{location.key()}|{start}|{end}|{normalized}".encode("utf-8")
        occurrence_id = hashlib.sha1(hash_source).hexdigest()[:16]
        return EditableOccurrence(
            occurrence_id=occurrence_id,
            location=location,
            run_start=start,
            run_end=end,
            text=text,
            normalized_text=normalized,
            color_hex="FF0000",
        )

    def _detect_header_logos(self, doc: Document) -> list[LogoTarget]:
        logo_targets: list[LogoTarget] = []

        for section_idx, section in enumerate(doc.sections):
            header = section.header
            blips = header._element.xpath(".//a:blip")
            embed_rel_ids = [
                blip.get(qn("r:embed"))
                for blip in blips
                if blip.get(qn("r:embed"))
            ]
            image_rel_ids = [
                rel_id
                for rel_id, rel in header.part.rels.items()
                if "/image" in rel.target_ref or rel.reltype.endswith("/image")
            ]
            ordered = [rid for rid in embed_rel_ids if rid in image_rel_ids]
            if not ordered:
                continue

            left_rel_id = ordered[0]
            right_rel_id = ordered[-1] if len(ordered) > 1 else None
            logo_targets.append(
                LogoTarget(
                    section_index=section_idx,
                    left_rel_id=left_rel_id,
                    right_rel_id=right_rel_id,
                )
            )

        return logo_targets

    def _detect_body_image_targets(self, doc: Document) -> list[BodyImageTarget]:
        targets: list[BodyImageTarget] = []
        seen: set[str] = set()

        for p_idx, paragraph in enumerate(doc.paragraphs):
            blips = paragraph._element.xpath(".//a:blip")
            rel_ids = [blip.get(qn("r:embed")) for blip in blips if blip.get(qn("r:embed"))]
            if not rel_ids:
                continue

            purpose = self._body_image_purpose(doc, p_idx)
            if purpose is None:
                continue

            for rel_id in rel_ids:
                if rel_id in seen:
                    continue
                seen.add(rel_id)
                targets.append(
                    BodyImageTarget(
                        rel_id=rel_id,
                        paragraph_index=p_idx,
                        purpose=purpose,
                    )
                )

        return targets

    def _body_image_purpose(self, doc: Document, paragraph_index: int) -> str | None:
        current_text = doc.paragraphs[paragraph_index].text.strip().casefold()
        nearby_text = " ".join(
            doc.paragraphs[i].text
            for i in range(paragraph_index, min(len(doc.paragraphs), paragraph_index + 4))
        ).casefold()
        has_chart_context = any(token in nearby_text for token in ("gráfico 01", "condição climática"))
        if ("gráfico 01" in current_text or "condição climática" in current_text) or (
            not current_text and has_chart_context
        ):
            return "climate_chart"

        prev_text = self._nearest_non_empty_paragraph_text(doc, paragraph_index, step=-1)
        next_text = self._nearest_non_empty_paragraph_text(doc, paragraph_index, step=1)
        prev_norm = normalize_fragment_text(prev_text)
        next_norm = normalize_fragment_text(next_text)
        prev_is_croqui_heading = bool(
            re.search(r"(?:^|\s)\d*\.?\s*croqui(?:\s|$)", prev_norm, flags=re.IGNORECASE)
        )
        if prev_is_croqui_heading and next_norm.startswith("croqui "):
            return "croqui"

        return None

    def _nearest_non_empty_paragraph_text(self, doc: Document, start_index: int, *, step: int) -> str:
        index = start_index + step
        while 0 <= index < len(doc.paragraphs):
            candidate = doc.paragraphs[index].text.strip()
            if candidate:
                return candidate
            index += step
        return ""
