from __future__ import annotations

from typing import TYPE_CHECKING, Sequence

if TYPE_CHECKING:
    from app.models.entities import EditableField

"""
Configuração manual dos itens exibidos em "Campos editáveis".

Este arquivo é o ponto único para programar a interface.
Você pode definir:
- campos de texto simples
- campos de imagem
- switches
- grupos repetíveis com botão "Adicionar"

Como configurar textos:
- sem `target`: cria um item de interface ainda não vinculado ao documento
- `target_label(...)`: liga o item ao label detectado pelo sistema
- `target_location(...)`: liga o item a uma ou mais localizações exatas do DOCX
- `target_field_id(...)`: liga o item a um `field_id` específico
- `target_value_contains(...)`: liga o item por um trecho do valor atual detectado

Como configurar imagens:
- sem `target`: cria um item de upload local ainda não vinculado ao DOCX
- `image_target("logo")`: troca a logo do cabeçalho esquerdo
- `image_target("chart")`: troca o gráfico climático detectado no corpo
- `image_target("croqui")`: troca a imagem do croqui detectada no corpo

Exemplos:

    text_field(
        "company_name",
        "Nome da empresa",
        category="identification",
        placeholder="Digite o nome da empresa",
    )

    image_field(
        "soil_photo",
        "Imagem do solo",
        category="soil_characteristics",
        description="Upload local enquanto o target ainda não foi definido.",
    )

    switch_field(
        "dps_text",
        "Texto DPS",
        category="conclusion",
    )

    repeatable_group(
        "photo_records",
        "Fotos registradas",
        category="photo_records",
        add_button_text="Adicionar foto",
        fields=[
            group_image_field("photo", "Foto"),
            group_text_field("description", "Descrição"),
        ],
    )
"""

TargetSpec = dict[str, object]
EditableItem = dict[str, object]
GroupFieldSpec = dict[str, object]

SUPPORTED_TEXT_TARGETS = {"draft", "label", "location", "field_id", "value_contains", "value_exact"}
SUPPORTED_IMAGE_TARGETS = {"logo", "chart", "croqui"}


def normalized(text: str) -> str:
    import unicodedata

    base = unicodedata.normalize("NFKD", text)
    base = "".join(ch for ch in base if not unicodedata.combining(ch))
    return base.upper().strip()


def section(category: str, title: str, description: str = "") -> dict[str, str]:
    return {
        "category": category,
        "title": title,
        "description": description,
    }


def target_label(*labels: str) -> TargetSpec:
    values = _non_empty_values(labels, field_name="labels")
    return {
        "kind": "label",
        "values": values,
    }


def target_location(*location_keys: str) -> TargetSpec:
    values = _non_empty_values(location_keys, field_name="location_keys")
    return {
        "kind": "location",
        "values": values,
    }


def target_field_id(*field_ids: str) -> TargetSpec:
    values = _non_empty_values(field_ids, field_name="field_ids")
    return {
        "kind": "field_id",
        "values": values,
    }


def draft_target() -> TargetSpec:
    return {
        "kind": "draft",
        "values": [],
    }


def target_value_contains(*snippets: str) -> TargetSpec:
    values = _non_empty_values(snippets, field_name="snippets")
    return {
        "kind": "value_contains",
        "values": values,
    }


def target_value_exact(*values: str) -> TargetSpec:
    clean_values = _non_empty_values(values, field_name="values")
    return {
        "kind": "value_exact",
        "values": clean_values,
    }


def image_target(action: str) -> TargetSpec:
    clean = str(action).strip().casefold()
    if clean not in SUPPORTED_IMAGE_TARGETS:
        options = ", ".join(sorted(SUPPORTED_IMAGE_TARGETS))
        raise ValueError(f"image_target aceita apenas: {options}")
    return {
        "kind": "image_action",
        "action": clean,
    }


def target_values(target: TargetSpec) -> list[str]:
    return [str(value).strip() for value in target.get("values", []) if str(value).strip()]


def _coerce_text_target(
    *,
    target: TargetSpec | None,
    match: str | Sequence[str] | None,
) -> TargetSpec:
    if target is not None and match is not None:
        raise ValueError("Use apenas um entre `target` e `match` em text_field.")
    if target is not None:
        return _validate_text_target(target)
    if match is not None:
        labels = [match] if isinstance(match, str) else list(match)
        return target_label(*[str(label) for label in labels])
    return draft_target()


def _coerce_image_target(
    *,
    target: TargetSpec | None,
    action: str | None,
) -> TargetSpec:
    if target is not None and action is not None:
        raise ValueError("Use apenas um entre `target` e `action` em image_field.")
    if target is not None:
        return _validate_image_target(target)
    if action is not None:
        return image_target(action)
    return draft_target()


def _validate_text_target(target: TargetSpec) -> TargetSpec:
    kind = str(target.get("kind", "")).strip()
    if kind not in SUPPORTED_TEXT_TARGETS:
        options = ", ".join(sorted(SUPPORTED_TEXT_TARGETS))
        raise ValueError(f"Target de texto inválido. Use: {options}")
    if kind == "draft":
        return draft_target()
    values = target_values(target)
    if not values:
        raise ValueError("Target de texto precisa ter pelo menos um valor.")
    return {
        "kind": kind,
        "values": values,
    }


def _validate_image_target(target: TargetSpec) -> TargetSpec:
    kind = str(target.get("kind", "")).strip()
    if kind == "draft":
        return draft_target()
    if kind != "image_action":
        raise ValueError("Target de imagem precisa ser criado com image_target(...).")
    action = str(target.get("action", "")).strip().casefold()
    if action not in SUPPORTED_IMAGE_TARGETS:
        options = ", ".join(sorted(SUPPORTED_IMAGE_TARGETS))
        raise ValueError(f"Target de imagem inválido. Use: {options}")
    return {
        "kind": "image_action",
        "action": action,
    }


def _non_empty_values(values: Sequence[str], *, field_name: str) -> list[str]:
    cleaned = [str(value).strip() for value in values if str(value).strip()]
    if not cleaned:
        raise ValueError(f"{field_name} precisa ter pelo menos um valor.")
    return cleaned


def text_field(
    item_id: str,
    title: str,
    *,
    target: TargetSpec | None = None,
    match: str | Sequence[str] | None = None,
    category: str = "general",
    order: int = 9999,
    placeholder: str = "",
    initial_value: str = "",
    initial_value_factory=None,
    preview_fallback: str = "",
    description: str = "",
    multiline: bool = False,
    hide_status_hint: bool = False,
) -> EditableItem:
    target_spec = _coerce_text_target(target=target, match=match)

    rule: EditableItem = {
        "item_id": item_id,
        "category": category,
        "order": order,
        "type": "text",
        "title": title,
        "target": target_spec,
        "placeholder": placeholder,
        "initial_value": initial_value,
        "preview_fallback": preview_fallback,
        "description": description,
    }
    if multiline:
        rule["multiline"] = True
    if hide_status_hint:
        rule["hide_status_hint"] = True
    if callable(initial_value_factory):
        rule["initial_value_factory"] = initial_value_factory
    return rule


def image_field(
    item_id: str,
    title: str,
    *,
    target: TargetSpec | None = None,
    action: str | None = None,
    category: str = "general",
    order: int = 9999,
    description: str = "",
    pick_button_text: str = "Selecionar imagem",
    clear_button_text: str = "Limpar",
) -> EditableItem:
    target_spec = _coerce_image_target(target=target, action=action)
    return {
        "item_id": item_id,
        "category": category,
        "order": order,
        "type": "image",
        "title": title,
        "target": target_spec,
        "description": description,
        "pick_button_text": pick_button_text,
        "clear_button_text": clear_button_text,
    }


def switch_field(
    item_id: str,
    title: str,
    *,
    category: str = "general",
    order: int = 9999,
    description: str = "",
    initial_value: bool = False,
    switch_label: str = "Ativar",
) -> EditableItem:
    return {
        "item_id": item_id,
        "category": category,
        "order": order,
        "type": "switch",
        "title": title,
        "description": description,
        "initial_value": bool(initial_value),
        "switch_label": switch_label,
    }


def group_text_field(
    field_id: str,
    title: str,
    *,
    placeholder: str = "",
    description: str = "",
    multiline: bool = False,
    value_prefix: str = "",
    value_prefix_pattern: str = "",
    value_suffix: str = "",
    value_suffix_pattern: str = "",
    force_plain: bool = False,
    plain_input_only: bool = False,
    preview_fallback: str = "",
    per_entry_targets=None,  # list[TargetSpec] | None
) -> GroupFieldSpec:
    """``value_prefix_pattern``/``value_suffix_pattern`` support ``{n}`` (1-based entry index)."""
    spec: GroupFieldSpec = {
        "field_id": field_id,
        "type": "text",
        "title": title,
        "placeholder": placeholder,
        "description": description,
    }
    if multiline:
        spec["multiline"] = True
    if value_prefix:
        spec["value_prefix"] = value_prefix
    if value_prefix_pattern:
        spec["value_prefix_pattern"] = value_prefix_pattern
    if value_suffix:
        spec["value_suffix"] = value_suffix
    if value_suffix_pattern:
        spec["value_suffix_pattern"] = value_suffix_pattern
    if force_plain:
        spec["force_plain"] = True
    if plain_input_only:
        spec["plain_input_only"] = True
    if preview_fallback:
        spec["preview_fallback"] = preview_fallback
    if per_entry_targets:
        spec["per_entry_targets"] = list(per_entry_targets)
    return spec


def group_date_field(
    field_id: str,
    title: str,
    *,
    description: str = "",
    value_prefix: str = "",
    preview_fallback: str = "",
    per_entry_targets=None,  # list[TargetSpec] | None
) -> GroupFieldSpec:
    """Campo de data para uso em grupos repetíveis."""
    spec: GroupFieldSpec = {
        "field_id": field_id,
        "type": "date",
        "title": title,
        "description": description,
    }
    if value_prefix:
        spec["value_prefix"] = value_prefix
    if preview_fallback:
        spec["preview_fallback"] = preview_fallback
    if per_entry_targets:
        spec["per_entry_targets"] = list(per_entry_targets)
    return spec


def group_image_field(
    field_id: str,
    title: str,
    *,
    description: str = "",
    action: str = "",
    pick_button_text: str = "Selecionar imagem",
    clear_button_text: str = "Limpar",
    weatherspark_button: bool = False,
) -> GroupFieldSpec:
    spec: GroupFieldSpec = {
        "field_id": field_id,
        "type": "image",
        "title": title,
        "description": description,
        "pick_button_text": pick_button_text,
        "clear_button_text": clear_button_text,
    }
    if action:
        spec["action"] = action
    if weatherspark_button:
        spec["weatherspark_button"] = True
    return spec


def group_heading(
    title: str,
    *,
    description: str = "",
) -> GroupFieldSpec:
    return {
        "type": "heading",
        "title": title,
        "description": description,
    }


def repeatable_group(
    item_id: str,
    title: str,
    *,
    category: str = "general",
    order: int = 9999,
    description: str = "",
    add_button_text: str = "Adicionar item",
    entry_title: str = "Item",
    initial_items: int = 1,
    fields: Sequence[GroupFieldSpec],
) -> EditableItem:
    field_specs = [dict(field) for field in fields]
    if not field_specs:
        raise ValueError("repeatable_group precisa ter pelo menos um subcampo.")
    if initial_items < 0:
        raise ValueError("repeatable_group não pode iniciar com quantidade negativa de itens.")
    return {
        "item_id": item_id,
        "category": category,
        "order": order,
        "type": "repeatable_group",
        "title": title,
        "description": description,
        "add_button_text": add_button_text,
        "entry_title": entry_title,
        "initial_items": int(initial_items),
        "fields": field_specs,
    }


FORM_SECTIONS: list[dict[str, str]] = [
    section(
        "identification",
        "Identificação",
        "Dados principais exibidos no topo do laudo.",
    ),
    section(
        "inspection_results",
        "Resultado das inspeções e medições",
        "Resumo da vistoria e bloco para adicionar uma ou mais medições.",
    ),
    section(
        "croqui",
        "Croqui",
        "Área para subir a imagem do croqui.",
    ),
    section(
        "photo_records",
        "Registro fotográfico",
        "Adicione quantas fotos forem necessárias com a respectiva descrição.",
    ),
    section(
        "conclusion",
        "Conclusão",
        "Opções finais do documento.",
    ),
]


def _current_date_fortaleza() -> str:
    from datetime import date

    months = [
        "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
        "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
    ]
    today = date.today()
    return f"Fortaleza, {today.day} de {months[today.month - 1]} de {today.year}"


EDITABLE_ITEMS: list[EditableItem] = [
    image_field(
        "company_logo",
        "Logo da empresa",
        target=image_target("logo"),
        category="identification",
        order=5,
        description="Faça upload da logo do cliente para o canto superior esquerdo do documento.",
        pick_button_text="Enviar logo",
        clear_button_text="Remover logo",
    ),
    text_field(
        "company_name",
        "Nome da empresa",
        target=target_value_exact("LA PLACE CONDOMINIUM"),
        category="identification",
        order=10,
        placeholder="Digite o nome da empresa",
        initial_value="",
        preview_fallback="Nome da empresa",
        description="Nome principal da empresa que aparece no relatório.",
    ),
    text_field(
        "company_address",
        "Endereço da empresa",
        target=target_value_exact(
            "RUA BENTO ALBUQUERQUE, S/N, PAPICU, FORTALEZA/CE",
            "Rua Bento Albuquerque, 2300, Papicu, Fortaleza/CE",
        ),
        category="identification",
        order=20,
        placeholder="Digite o endereço da empresa",
        initial_value="",
        preview_fallback="Endereço da empresa",
        description="Pode incluir rua, número, bairro, cidade e CEP.",
        multiline=True,
    ),
    text_field(
        "current_date",
        "Data atual",
        target=target_value_contains("Fortaleza,"),
        category="identification",
        order=30,
        placeholder="Digite a data atual",
        preview_fallback="Data atual",
        description="Data usada no cabeçalho ou no fechamento do relatório.",
        initial_value_factory=_current_date_fortaleza,
    ),
    text_field(
        "measurement_date",
        "Data da medição",
        target=target_value_exact("26 de Março de 2026"),
        category="identification",
        order=40,
        placeholder="Digite a data da medição",
        preview_fallback="Data da medição",
        description="Data específica em que a medição foi realizada.",
    ),
    text_field(
        "residence_type",
        "Tipo da residência",
        target=target_value_exact("CONDOMÍNIO RESIDENCIAL"),
        category="inspection_results",
        order=10,
        placeholder="Digite o tipo da residência",
        preview_fallback="Tipo da residência",
        description="Exemplo: condomínio residencial, casa térrea, sobrado.",
    ),
    text_field(
        "inspection_description",
        "Descrição",
        target=target_value_contains("Copperweld"),
        category="inspection_results",
        order=20,
        placeholder="Descreva o resultado geral da inspeção",
        preview_fallback="Descrição da inspeção",
        description="Resumo textual do resultado das inspeções e medições.",
        multiline=True,
    ),
    repeatable_group(
        "measurement_entries",
        "Medições",
        category="inspection_results",
        order=30,
        description="Adicione quantas medições forem necessárias usando o botão abaixo.",
        add_button_text="Adicionar medição",
        entry_title="Medição",
        initial_items=1,
        fields=[
            group_text_field(
                "title",
                "Título da medição",
                placeholder="Ex: Barramento de equipotencialização do Gerador, Torres Tulip e Violet",
                description="O número da medição é adicionado automaticamente ao final.",
                value_suffix_pattern=" – Medição {n}",
                preview_fallback="Título da Medição",
                per_entry_targets=[
                    target_value_contains("Torres Tulip e Violet – Medição 01"),
                    target_value_contains("Jasmin e Lilac"),
                ],
            ),
            group_text_field(
                "description",
                "Descrição",
                placeholder="Ex: Foram realizadas medições a partir do barramento de equipotencialização...",
                multiline=True,
                preview_fallback="Descrição da medição",
                per_entry_targets=[
                    target_value_contains("Foram realizadas medições"),
                    target_value_contains("Foram realizadas medições"),
                ],
            ),
            group_text_field(
                "main_ground",
                "Terra principal (E)",
                value_prefix="Terra principal (E) - ",
                value_prefix_pattern="Medição {n} - ",
                placeholder="Ex: Barramento de equipotencialização do gerador, Torres Tulip e Violet",
                plain_input_only=True,
                per_entry_targets=[
                    target_value_contains("Medição 01 – Barramento de equipotencialização do gerador"),
                    target_value_contains("Medição 02 – Barramento de equipotencialização do gerador"),
                ],
            ),
            group_text_field(
                "current_aux_electrode",
                "Eletrodo Auxiliar de Corrente (H)",
                value_prefix="Eletrodo Auxiliar de Corrente (H) – ",
                placeholder="Ex: 10 metros do Terra Principal",
                plain_input_only=True,
                per_entry_targets=[
                    target_value_contains("metros do Terra Principal"),
                    target_value_contains("metros do Terra Principal"),
                ],
            ),
            group_text_field(
                "voltage_aux_electrode",
                "Eletrodo Auxiliar de Tensão (S)",
                value_prefix="Eletrodo Auxiliar de Tensão (S) – ",
                placeholder="Ex: Posicionado na distância 06m",
                plain_input_only=True,
                per_entry_targets=[
                    target_value_contains("Posicionado na distância"),
                    target_value_contains("Posicionado na distância"),
                ],
            ),
            group_text_field(
                "average_resistance_ohm",
                "Média da resistência (Ohm)",
                placeholder="Ex: 1,64",
                per_entry_targets=[
                    target_value_exact("1,64"),
                    target_value_exact("0,72"),
                ],
            ),
            group_text_field(
                "soil_average_resistance",
                "Resultado final (Resistência Média)",
                value_prefix="Resultado Final da Medição (Resistência Média): ",
                value_suffix=" Ω",
                placeholder="Ex: 0,505",
                per_entry_targets=[
                    target_value_contains("0,505"),
                    target_value_contains("0,28 \u03a9"),
                ],
            ),
            group_heading(
                "Características gerais",
                description="Condições gerais do ambiente no momento desta medição.",
            ),
            group_date_field(
                "measurement_date",
                "Data da medição",
                value_prefix="Data da Medição: ",
                preview_fallback="Data da Medição: ",
                per_entry_targets=[
                    target_value_contains("Data da Medição"),
                    target_value_contains("Data da Medição"),
                ],
            ),
            group_text_field(
                "measurement_time",
                "Horário da medição",
                value_prefix="Horário: ",
                placeholder="Ex: 11h10min às 11h25min",
                per_entry_targets=[
                    target_value_contains("11h10min"),
                    target_value_contains("11h30min"),
                ],
            ),
            group_text_field(
                "ambient_temperature",
                "Temperatura ambiente",
                value_prefix="Temperatura Ambiente: ",
                value_suffix="ºC",
                placeholder="Ex: 28ºC",
                per_entry_targets=[
                    target_value_contains("Temperatura Ambiente:"),
                    target_value_contains("Temperatura Ambiente:"),
                ],
            ),
            group_text_field(
                "corrosion_zone",
                "Zona de corrosão",
                value_prefix="Zona de corrosão: ",
                placeholder="Ex: Severa",
                per_entry_targets=[
                    target_value_contains("Zona de corros"),
                    target_value_contains("Zona de corros"),
                ],
            ),
            group_text_field(
                "inspection_frequency",
                "Periodicidade de inspeção",
                value_prefix="Periodicidade de inspeção: ",
                placeholder="Ex: 1 ano",
                per_entry_targets=[
                    target_value_contains("Periodicidade de"),
                    target_value_contains("Periodicidade de"),
                ],
            ),
            group_heading(
                "Características do solo",
                description="Informações do terreno e imagem de apoio desta medição.",
            ),
            group_text_field(
                "soil_graded",
                "Terraplanado",
                value_prefix="Terraplanado: ",
                placeholder="Ex: Sim",
                per_entry_targets=[
                    target_value_contains("Terraplanado:"),
                    target_value_contains("Terraplanado:"),
                ],
            ),
            group_text_field(
                "soil_compacted",
                "Compactado",
                value_prefix="Compactado: ",
                placeholder="Ex: Sim",
                per_entry_targets=[
                    target_value_contains("Compactado:"),
                    target_value_contains("Compactado:"),
                ],
            ),
            group_text_field(
                "surface_layer_type",
                "Tipo de camada superficial",
                value_prefix="Tipo de Camada Superficial: ",
                placeholder="Ex: Arenoso - Argiloso",
                per_entry_targets=[
                    target_value_contains("Tipo de Camada Superficial:"),
                    target_value_contains("Tipo de Camada Superficial:"),
                ],
            ),
            group_text_field(
                "apparent_humidity_state",
                "Estado aparente de umidade",
                value_prefix="Estado aparente de umidade: ",
                placeholder="Ex: Seco",
                per_entry_targets=[
                    target_value_contains("Estado aparente de umidade:"),
                    target_value_contains("Estado aparente de umidade:"),
                ],
            ),
            group_text_field(
                "season",
                "Estação do ano",
                value_prefix="Estação do Ano: ",
                placeholder="Ex: Quadra Chuvosa",
                per_entry_targets=[
                    target_value_contains("Estação do Ano"),
                    target_value_contains("Estação do Ano"),
                ],
            ),
            group_image_field(
                "support_image",
                "Imagem de apoio",
                description="Gráfico climático desta medição.",
                action="chart",
                pick_button_text="Enviar imagem",
                clear_button_text="Remover imagem",
                weatherspark_button=True,
            ),
        ],
    ),
    image_field(
        "croqui_image",
        "Imagem do croqui",
        target=image_target("croqui"),
        category="croqui",
        order=10,
        description="O croqui fica vazio por padrão. Envie a imagem que deve aparecer no documento.",
        pick_button_text="Enviar croqui",
        clear_button_text="Remover croqui",
    ),
    repeatable_group(
        "photo_records_gallery",
        "Fotos registradas",
        category="photo_records",
        order=10,
        description="Adicione fotos e descrições. Cada página comporta 3 fotos.",
        add_button_text="Adicionar foto",
        entry_title="Foto",
        initial_items=0,
        fields=[
            group_image_field(
                "photo",
                "Foto",
                pick_button_text="Enviar foto",
                clear_button_text="Remover foto",
            ),
            group_text_field(
                "description",
                "Descrição",
                placeholder="Ex: Caixa de equipotencialização (Torres Tulip e Violet)",
            ),
        ],
    ),
    switch_field(
        "dps_text",
        "Texto DPS",
        category="conclusion",
        order=10,
        description="Ative quando a conclusão deve incluir o texto DPS.",
        switch_label="Ativar texto DPS",
    ),
]


SECTION_META_BY_CATEGORY: dict[str, dict[str, str]] = {
    str(item["category"]): item for item in FORM_SECTIONS
}

CATEGORY_ORDER: list[str] = [str(item["category"]) for item in FORM_SECTIONS]

TEXT_FIELD_RULES: list[EditableItem] = [
    item for item in EDITABLE_ITEMS if str(item.get("type", "text")) == "text"
]

IMAGE_ITEMS: list[EditableItem] = [
    item for item in EDITABLE_ITEMS if str(item.get("type", "text")) == "image"
]

SWITCH_ITEMS: list[EditableItem] = [
    item for item in EDITABLE_ITEMS if str(item.get("type", "text")) == "switch"
]

REPEATABLE_GROUP_ITEMS: list[EditableItem] = [
    item for item in EDITABLE_ITEMS if str(item.get("type", "text")) == "repeatable_group"
]

ITEM_POSITION_BY_ID: dict[str, int] = {
    str(item.get("item_id", "")).strip(): int(item.get("order", 9999))
    for item in EDITABLE_ITEMS
    if str(item.get("item_id", "")).strip()
}


def configured_item_count() -> int:
    return len(EDITABLE_ITEMS)


def section_title(category: str) -> str:
    meta = SECTION_META_BY_CATEGORY.get(category)
    if meta:
        return str(meta.get("title", category.capitalize()))
    return category.replace("_", " ").capitalize()


def section_description(category: str) -> str:
    meta = SECTION_META_BY_CATEGORY.get(category)
    if not meta:
        return ""
    return str(meta.get("description", "")).strip()


def text_rule_for_field(field: EditableField) -> EditableItem | None:
    for rule in TEXT_FIELD_RULES:
        if text_rule_matches_field(rule, field):
            return rule
    return None


def text_rule_for_label(label: str) -> EditableItem | None:
    label_n = normalized(label)
    for rule in TEXT_FIELD_RULES:
        target = text_rule_target(rule)
        if str(target.get("kind")) != "label":
            continue
        aliases = [normalized(str(v)) for v in target_values(target)]
        if label_n in aliases:
            return rule
    return None


def text_rule_matches_field(rule: EditableItem, field: EditableField) -> bool:
    target = text_rule_target(rule)
    kind = str(target.get("kind", "")).strip()
    values = target_values(target)

    if kind == "draft":
        return False

    if kind == "label":
        field_label = normalized(field.label)
        return field_label in {normalized(value) for value in values}

    if kind == "location":
        field_locations = {occ.location.key() for occ in field.occurrences}
        return bool(field_locations & set(values))

    if kind == "field_id":
        return field.field_id in set(values)

    if kind == "value_contains":
        field_value = normalized(field.value)
        return any(normalized(value) in field_value for value in values)

    if kind == "value_exact":
        field_value = normalized(field.value)
        return field_value in {normalized(value) for value in values}

    return False


def text_rule_target(rule: EditableItem) -> TargetSpec:
    raw_target = rule.get("target")
    if isinstance(raw_target, dict):
        return raw_target

    if "match_labels" in rule:
        return target_label(*[str(v) for v in rule.get("match_labels", [])])
    if "match_label" in rule:
        return target_label(str(rule.get("match_label", "")))
    if "location_keys" in rule:
        return target_location(*[str(v) for v in rule.get("location_keys", [])])
    if "location_key" in rule:
        return target_location(str(rule.get("location_key", "")))
    if "field_ids" in rule:
        return target_field_id(*[str(v) for v in rule.get("field_ids", [])])
    if "field_id_target" in rule:
        return target_field_id(str(rule.get("field_id_target", "")))
    raise ValueError(f"Item de texto sem target configurado: {rule}")


def image_item_action(item: EditableItem) -> str:
    raw_target = item.get("target")
    if isinstance(raw_target, dict):
        kind = str(raw_target.get("kind", "")).strip()
        if kind == "image_action":
            return str(raw_target.get("action", "")).strip().casefold()
        if kind == "draft":
            return ""
    legacy = str(item.get("action", "")).strip().casefold()
    if legacy:
        return legacy
    raise ValueError(f"Item de imagem sem target/action configurado: {item}")


def target_description(target: TargetSpec) -> str:
    kind = str(target.get("kind", "")).strip()
    values = target_values(target)
    if kind == "draft":
        return "ainda sem vínculo com o documento"
    if kind == "label":
        return "label: " + ", ".join(values)
    if kind == "location":
        return "location_key: " + ", ".join(values)
    if kind == "field_id":
        return "field_id: " + ", ".join(values)
    if kind == "value_contains":
        return "valor contém: " + ", ".join(values)
    if kind == "value_exact":
        return "valor exato: " + ", ".join(values)
    if kind == "image_action":
        return "image_action: " + str(target.get("action", ""))
    return "target desconhecido"


def text_rule_item_id(rule: EditableItem) -> str:
    raw = str(rule.get("item_id", "")).strip()
    if raw:
        return raw
    target = text_rule_target(rule)
    values = target_values(target)
    if values:
        return normalized(values[0]).lower().replace(" ", "_")
    return "item_sem_id"


def image_item_id(item: EditableItem) -> str:
    raw = str(item.get("item_id", "")).strip()
    if raw:
        return raw
    title = str(item.get("title", "imagem"))
    return normalized(title).lower().replace(" ", "_")


def item_id(item: EditableItem) -> str:
    raw = str(item.get("item_id", "")).strip()
    if raw:
        return raw
    return normalized(str(item.get("title", "item"))).lower().replace(" ", "_")


def item_position(item_id: str, fallback_order: int = 9999) -> int:
    if item_id in ITEM_POSITION_BY_ID:
        return int(ITEM_POSITION_BY_ID[item_id])
    return fallback_order


def items_for_category(category: str) -> list[EditableItem]:
    items = [item for item in EDITABLE_ITEMS if item.get("category") == category]
    return sorted(
        items,
        key=lambda item: (
            item_position(item_id(item), int(item.get("order", 9999))),
            str(item.get("title", "")),
        ),
    )


def text_items_for_category(category: str) -> list[EditableItem]:
    items = [item for item in TEXT_FIELD_RULES if item.get("category") == category]
    return sorted(
        items,
        key=lambda item: (
            item_position(text_rule_item_id(item), int(item.get("order", 9999))),
            str(item.get("title", "")),
        ),
    )


def image_items_for_category(category: str) -> list[EditableItem]:
    items = [item for item in IMAGE_ITEMS if item.get("category") == category]
    return sorted(
        items,
        key=lambda item: (
            item_position(image_item_id(item), int(item.get("order", 9999))),
            str(item.get("title", "")),
        ),
    )
