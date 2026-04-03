from __future__ import annotations

import app.editable_fields_config as editable_cfg
from app.models.entities import EditableField, EditableOccurrence, ParagraphLocation


def _field(
    *,
    label: str,
    field_id: str = "field_demo",
    location_key_paragraph: int = 10,
    value: str = "Valor",
) -> EditableField:
    occurrence = EditableOccurrence(
        occurrence_id="occ_demo",
        location=ParagraphLocation(
            story="document",
            section_index=0,
            paragraph_index=location_key_paragraph,
        ),
        run_start=0,
        run_end=0,
        text=value,
        normalized_text=value.casefold(),
        color_hex="FF0000",
    )
    return EditableField(
        field_id=field_id,
        label=label,
        value=value,
        linked_group_id="group_demo",
        occurrences=(occurrence,),
    )


def test_editable_items_are_materialized_from_single_list() -> None:
    assert editable_cfg.configured_item_count() == len(editable_cfg.EDITABLE_ITEMS)
    assert editable_cfg.configured_item_count() == (
        len(editable_cfg.TEXT_FIELD_RULES)
        + len(editable_cfg.IMAGE_ITEMS)
        + len(editable_cfg.SWITCH_ITEMS)
        + len(editable_cfg.REPEATABLE_GROUP_ITEMS)
    )


def test_text_field_builder_supports_explicit_target() -> None:
    rule = editable_cfg.text_field(
        "company_cnpj",
        "CNPJ",
        target=editable_cfg.target_label("CNPJ", "CNPJ DA EMPRESA"),
        category="identification",
        order=40,
        preview_fallback="00.000.000/0000-00",
    )

    assert rule["item_id"] == "company_cnpj"
    assert editable_cfg.text_rule_target(rule) == {
        "kind": "label",
        "values": ["CNPJ", "CNPJ DA EMPRESA"],
    }


def test_text_field_builder_without_target_creates_draft_item() -> None:
    rule = editable_cfg.text_field(
        "inspection_notes",
        "Observações da inspeção",
        category="inspection_results",
        placeholder="Digite as observações",
    )

    assert editable_cfg.text_rule_target(rule) == {
        "kind": "draft",
        "values": [],
    }
    assert editable_cfg.target_description(editable_cfg.text_rule_target(rule)) == (
        "ainda sem vínculo com o documento"
    )


def test_text_rule_matches_by_label() -> None:
    rule = editable_cfg.text_field(
        "company_address",
        "Endereço da empresa",
        target=editable_cfg.target_label("ENDEREÇO"),
    )
    field = _field(label="ENDEREÇO")
    assert editable_cfg.text_rule_matches_field(rule, field)


def test_text_rule_matches_by_location() -> None:
    rule = editable_cfg.text_field(
        "custom_location_item",
        "Campo por localização",
        target=editable_cfg.target_location("document|s0|troot|r-|c-|p77"),
    )
    field = _field(label="Outro label", location_key_paragraph=77)
    assert editable_cfg.text_rule_matches_field(rule, field)


def test_text_rule_matches_by_field_id() -> None:
    rule = editable_cfg.text_field(
        "custom_field_id_item",
        "Campo por field_id",
        target=editable_cfg.target_field_id("field_custom_001"),
    )
    field = _field(label="Outro label", field_id="field_custom_001")
    assert editable_cfg.text_rule_matches_field(rule, field)


def test_text_rule_matches_by_value_contains() -> None:
    rule = editable_cfg.text_field(
        "residence_type",
        "Tipo residencial",
        target=editable_cfg.target_value_contains("CONDOMÍNIO RESIDENCIAL"),
    )
    field = _field(label="Campo 6", value="CONDOMÍNIO RESIDENCIAL")
    assert editable_cfg.text_rule_matches_field(rule, field)


def test_draft_text_rule_never_matches_document_field() -> None:
    rule = editable_cfg.text_field(
        "draft_result",
        "Resultado manual",
        category="inspection_results",
    )
    field = _field(label="Campo qualquer")
    assert not editable_cfg.text_rule_matches_field(rule, field)


def test_image_field_uses_target_action() -> None:
    item = editable_cfg.image_field(
        "climate_chart",
        "Gráfico climático",
        target=editable_cfg.image_target("chart"),
    )
    assert editable_cfg.image_item_action(item) == "chart"


def test_image_field_without_target_creates_draft_item() -> None:
    item = editable_cfg.image_field(
        "inspection_photo",
        "Foto da inspeção",
        category="inspection_results",
    )
    assert item["target"] == {"kind": "draft", "values": []}
    assert editable_cfg.image_item_action(item) == ""


def test_switch_field_builder_creates_switch_item() -> None:
    item = editable_cfg.switch_field(
        "dps_text",
        "Texto DPS",
        category="conclusion",
        initial_value=True,
    )
    assert item["type"] == "switch"
    assert item["initial_value"] is True


def test_repeatable_group_builder_creates_repeater_item() -> None:
    item = editable_cfg.repeatable_group(
        "photo_gallery",
        "Fotos",
        category="photo_records",
        add_button_text="Adicionar foto",
        fields=[
            editable_cfg.group_image_field("photo", "Foto"),
            editable_cfg.group_text_field("description", "Descrição", multiline=True),
        ],
    )
    assert item["type"] == "repeatable_group"
    assert item["add_button_text"] == "Adicionar foto"
    assert len(item["fields"]) == 2


def test_group_heading_builder_creates_heading_item() -> None:
    item = editable_cfg.group_heading(
        "Características gerais",
        description="Separador visual dentro da medição.",
    )
    assert item["type"] == "heading"
    assert item["title"] == "Características gerais"


def test_sections_and_order_helpers_expose_ui_metadata() -> None:
    assert editable_cfg.section_title("identification") == "Identificação"
    assert editable_cfg.section_title("inspection_results") == "Resultado das inspeções e medições"
    assert editable_cfg.section_description("inspection_results")
    assert editable_cfg.item_position("measurement_entries") == 30
    assert editable_cfg.item_position("dps_text") == 10


def test_items_for_category_keeps_configured_order() -> None:
    items = editable_cfg.items_for_category("identification")
    assert [item["item_id"] for item in items] == [
        "company_name",
        "company_address",
        "current_date",
        "measurement_date",
    ]


def test_company_name_item_targets_legacy_template_value_and_uses_placeholder_default() -> None:
    item = next(item for item in editable_cfg.EDITABLE_ITEMS if item["item_id"] == "company_name")

    assert editable_cfg.text_rule_target(item) == {
        "kind": "value_exact",
        "values": ["LA PLACE CONDOMINIUM"],
    }
    assert item["initial_value"] == ""
    assert item["preview_fallback"] == "Nome da empresa"


def test_company_address_item_targets_both_legacy_template_values_and_uses_placeholder_default() -> None:
    item = next(item for item in editable_cfg.EDITABLE_ITEMS if item["item_id"] == "company_address")

    assert editable_cfg.text_rule_target(item) == {
        "kind": "value_exact",
        "values": [
            "RUA BENTO ALBUQUERQUE, S/N, PAPICU, FORTALEZA/CE",
            "Rua Bento Albuquerque, 2300, Papicu, Fortaleza/CE",
        ],
    }
    assert item["initial_value"] == ""
    assert item["preview_fallback"] == "Endereço da empresa"


def test_measurement_group_contains_general_and_soil_blocks() -> None:
    measurement_group = next(item for item in editable_cfg.EDITABLE_ITEMS if item["item_id"] == "measurement_entries")
    field_titles = [str(field.get("title", "")) for field in measurement_group["fields"]]
    assert "Características gerais" in field_titles
    assert "Características do solo" in field_titles
    assert "Horário da medição" in field_titles
    assert "Imagem de apoio" in field_titles
