#!/usr/bin/env python3

from __future__ import annotations

from app.config import default_template_path
from app.services.field_extractor import FieldExtractor
from app.services.field_mapper import FieldMapper
from app.services.template_analyzer import TemplateAnalyzer


def _slug(value: str) -> str:
    return (
        value.strip()
        .casefold()
        .replace(" ", "_")
        .replace("/", "_")
        .replace("-", "_")
    )


def main() -> int:
    template_path = default_template_path()
    if not template_path.exists():
        print(f"Template não encontrado: {template_path}")
        return 1

    analysis = TemplateAnalyzer().analyze(template_path)
    extracted = FieldExtractor().extract(analysis)
    fields = FieldMapper().map_fields(template_path, extracted)

    print(f"Template: {template_path}")
    print(f"Campos detectados: {len(fields)}")
    print()
    print("Use os valores abaixo em app/editable_fields_config.py.")
    print("Exemplo por label:")
    print('  text_field("meu_campo", "Meu Campo", target=target_label("NOME DA EMPRESA"))')
    print("Exemplo por localização:")
    print('  text_field("meu_campo", "Meu Campo", target=target_location("document|s0|troot|r-|c-|p10"))')
    print()

    for index, field in enumerate(fields, start=1):
        print("=" * 90)
        print(f"{index:02d}. {field.label}")
        print(f"item_id sugerido: {_slug(field.label)}")
        print(f"field_id: {field.field_id}")
        print(f"valor atual: {field.value!r}")
        print(f"categoria: {field.category}")
        print(f"ocorrências: {field.occurrence_count}")
        print("location_keys:")
        for occurrence in field.occurrences:
            print(f"  - {occurrence.location.key()}  # {occurrence.location.display()}")
        print()

    print("=" * 90)
    print("Alvos de imagem suportados:")
    print('  - image_field("company_logo", "Logo", target=image_target("logo"))')
    print('  - image_field("climate_chart", "Gráfico", target=image_target("chart"))')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
