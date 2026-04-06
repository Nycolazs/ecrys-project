from __future__ import annotations

import hashlib
import logging
import re
import unicodedata
from collections import defaultdict

from app.models.entities import EditableField, EditableOccurrence, TemplateAnalysisResult

LOGGER = logging.getLogger("engelinc_documentos.field_extractor")


class FieldExtractor:
    def extract(self, analysis: TemplateAnalysisResult) -> tuple[EditableField, ...]:
        grouped: dict[str, list[EditableOccurrence]] = defaultdict(list)
        for occurrence in analysis.editable_occurrences:
            key = self._canonical_group_key(occurrence.normalized_text)
            grouped[key].append(occurrence)

        fields: list[EditableField] = []
        for field_index, (normalized, occurrences) in enumerate(grouped.items(), start=1):
            group_id = self._stable_group_id(normalized)
            field_id = self._stable_field_id(normalized, field_index)
            field = EditableField(
                field_id=field_id,
                label=f"Editable Field {field_index}",
                value=occurrences[0].text,
                linked_group_id=group_id,
                occurrences=tuple(occurrences),
            )
            fields.append(field)

        LOGGER.info("Extracted %s logical fields from %s occurrences", len(fields), len(analysis.editable_occurrences))
        return tuple(fields)

    @staticmethod
    def _canonical_group_key(normalized_text: str) -> str:
        value = normalized_text.strip().casefold()
        value = unicodedata.normalize("NFD", value)
        value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
        value = re.sub(r"[\.,;:!?]+$", "", value)
        value = re.sub(r"\s+", " ", value)
        return value

    @staticmethod
    def _stable_field_id(normalized_text: str, index: int) -> str:
        digest = hashlib.sha1(normalized_text.encode("utf-8")).hexdigest()[:10]
        return f"field_{index:03d}_{digest}"

    @staticmethod
    def _stable_group_id(normalized_text: str) -> str:
        digest = hashlib.sha1(normalized_text.encode("utf-8")).hexdigest()[:12]
        return f"group_{digest}"
