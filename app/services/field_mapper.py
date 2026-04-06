from __future__ import annotations

import logging
import re
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from docx import Document

from app.config.field_overrides import (
    FIELD_ORDER_PRIORITY,
    LOCATION_LABEL_OVERRIDES,
    LOCATION_ORDER_OVERRIDES,
    VALUE_LABEL_REGEX_OVERRIDES,
)
from app.models.entities import EditableField
from app.services.location_resolver import resolve_paragraph

LOGGER = logging.getLogger("engelinc_documentos.field_mapper")

_CATEGORY_RULES: tuple[tuple[str, str], ...] = (
    (r"(condom[ií]nio|cliente|empresa|respons[aá]vel|nome)", "identification"),
    (r"(endere[cç]o|rua|avenida|bairro|cep)", "address"),
    (r"(cidade|munic[ií]pio|estado|uf)", "location"),
    (r"(data|dia|m[eê]s|ano)", "date"),
    (r"(resultado|medi[cç][aã]o|medida|laudo|valor|tens[aã]o)", "measurement"),
)


class FieldMapper:
    def map_fields(self, template_path: Path, extracted_fields: tuple[EditableField, ...]) -> tuple[EditableField, ...]:
        doc = Document(template_path)
        mapped: list[EditableField] = []

        for idx, field in enumerate(extracted_fields, start=1):
            label = self._derive_label(doc, field, idx)
            label = self._apply_label_customization(field, label)
            value = self._derive_value(field, label)
            category = self._derive_category(label, value)
            if label == "DATA ATUAL":
                category = "identification"
            mapped.append(replace(field, label=label, value=value, category=category))

        mapped = self._reorder_template_fields(mapped)
        mapped = self._reorder_by_customization(mapped)

        LOGGER.info("Mapped %s fields to UI labels", len(mapped))
        return tuple(mapped)

    def _derive_label(self, doc: Document, field: EditableField, index: int) -> str:
        forced = self._template_specific_label(field)
        if forced:
            return forced

        first_occ = field.occurrences[0]
        paragraph = resolve_paragraph(doc, first_occ.location)
        full_text = paragraph.text
        value = first_occ.text.strip()
        prefix = ""
        if value and value in full_text:
            prefix = full_text.split(value, 1)[0].strip()

        if ":" in prefix:
            candidate = prefix.split(":")[-1].strip()
        else:
            candidate = prefix

        candidate = re.sub(r"\s+", " ", candidate)
        candidate = candidate[-48:].strip(" -–—:\t")
        if not candidate:
            candidate = f"Campo {index}"
        return candidate[:1].upper() + candidate[1:]

    def _template_specific_label(self, field: EditableField) -> str | None:
        sample = field.value.strip()
        normalized = sample.casefold()

        if self._looks_like_page_count_text(sample):
            return "QUANTIDADE DE FOLHAS"

        if self._looks_like_city_full_date(sample):
            return "DATA ATUAL"

        if self._looks_like_address(sample):
            return "ENDEREÇO DA EMPRESA"

        company_tokens = (
            "condom",
            "condominium",
            "ltda",
            "s/a",
            "sa",
            "empresa",
        )
        has_company_token = any(token in normalized for token in company_tokens)
        is_visual_name = len(sample) >= 6 and sum(ch.isalpha() for ch in sample) >= 6

        if field.occurrence_count >= 2 and has_company_token and is_visual_name:
            return "NOME DA EMPRESA"

        return None

    def _apply_label_customization(self, field: EditableField, current_label: str) -> str:
        for occurrence in field.occurrences:
            forced = LOCATION_LABEL_OVERRIDES.get(occurrence.location.key())
            if forced:
                return forced

        value = field.value
        for pattern, forced_label in VALUE_LABEL_REGEX_OVERRIDES:
            if re.search(pattern, value, flags=re.IGNORECASE):
                return forced_label

        return current_label

    def _looks_like_address(self, text: str) -> bool:
        blob = text.casefold()
        markers = (
            "rua ",
            "avenida",
            "av.",
            "bairro",
            "fortaleza",
            "/ce",
            "cep",
        )
        return any(m in blob for m in markers)

    def _looks_like_page_count_text(self, text: str) -> bool:
        return bool(
            re.search(r"\b\d{1,3}\s+folhas?\b", text, flags=re.IGNORECASE)
        )

    def _derive_value(self, field: EditableField, label: str) -> str:
        if label == "QUANTIDADE DE FOLHAS":
            return "{quantidade total de paginas} folhas"
        if label != "DATA ATUAL":
            return field.value
        return self._render_current_date_value(field.value)

    def _render_current_date_value(self, original: str) -> str:
        city = self._extract_city_prefix(original)
        now = datetime.now()
        month_name = self._pt_month_name(now.month)
        if city:
            return f"{city}, {now.day} de {month_name} de {now.year}"
        return f"{now.day} de {month_name} de {now.year}"

    def _extract_city_prefix(self, text: str) -> str:
        if "," not in text:
            return ""
        return text.split(",", 1)[0].strip()

    def _looks_like_city_full_date(self, text: str) -> bool:
        value = text.strip()
        return bool(
            re.match(
                r"^[^,\n]{2,},\s*\d{1,2}\s+de\s+[A-Za-zÀ-ÿ]+\s+de\s+\d{4}$",
                value,
                flags=re.IGNORECASE,
            )
        )

    def _pt_month_name(self, month: int) -> str:
        names = [
            "Janeiro",
            "Fevereiro",
            "Março",
            "Abril",
            "Maio",
            "Junho",
            "Julho",
            "Agosto",
            "Setembro",
            "Outubro",
            "Novembro",
            "Dezembro",
        ]
        return names[month - 1]

    def _reorder_template_fields(self, fields: list[EditableField]) -> list[EditableField]:
        company_idx = next((i for i, f in enumerate(fields) if f.label == "NOME DA EMPRESA"), None)
        date_idx = next((i for i, f in enumerate(fields) if f.label == "DATA ATUAL"), None)
        if company_idx is None or date_idx is None or date_idx == company_idx + 1:
            return fields

        date_field = fields.pop(date_idx)
        if date_idx < company_idx:
            insert_at = company_idx
        else:
            insert_at = company_idx + 1
        fields.insert(insert_at, date_field)
        return fields

    def _derive_category(self, label: str, value: str) -> str:
        blob = f"{label} {value}".casefold()
        for pattern, category in _CATEGORY_RULES:
            if re.search(pattern, blob, flags=re.IGNORECASE):
                return category
        return "general"

    def _reorder_by_customization(self, fields: list[EditableField]) -> list[EditableField]:
        priority_index = {label: idx for idx, label in enumerate(FIELD_ORDER_PRIORITY)}

        def field_order_key(item: EditableField) -> tuple[int, int, str]:
            first_loc_key = item.occurrences[0].location.key()
            if first_loc_key in LOCATION_ORDER_OVERRIDES:
                return (-1, LOCATION_ORDER_OVERRIDES[first_loc_key], item.label)

            p = priority_index.get(item.label)
            if p is not None:
                return (0, p, item.label)

            return (1, 9999, item.label)

        return sorted(fields, key=field_order_key)
