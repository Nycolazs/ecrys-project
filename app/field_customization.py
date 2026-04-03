from __future__ import annotations

"""
Configurações para personalizar os campos na interface.

Você pode alterar aqui:
- nome do campo (label)
- posição do campo na lista
- regras por localização no documento
- regras por conteúdo do valor

IMPORTANTE:
- `location.key()` segue o formato: story|sX|tY|rZ|cW|pN
- Exemplo de story: document, header, footer
"""

# Renomeia campos por localização exata no documento.
# Exemplo: "document|s0|troot|r-|c-|p10": "NOME DA EMPRESA"
LOCATION_LABEL_OVERRIDES: dict[str, str] = {
    # Preencha conforme necessário.
}


# Renomeia campos por regex aplicada no valor do campo.
# Ordem importa: primeira regra que casar será usada.
VALUE_LABEL_REGEX_OVERRIDES: list[tuple[str, str]] = [
    # Detecção de "DATA DA MEDIÇÃO" (measurement date)
    (r".*medi[cç][aã]o.*", "DATA DA MEDIÇÃO"),
    (r"^(?:\d{1,2})[/-](?:\d{1,2})[/-](?:\d{2,4})$", "DATA DA MEDIÇÃO"),
]


# Define ordem dos labels na UI (prioridade maior no topo).
# Qualquer label não listado fica após estes, mantendo ordem original.
FIELD_ORDER_PRIORITY: list[str] = [
    "NOME DA EMPRESA",
    "DATA ATUAL",
    "DATA DA MEDIÇÃO",
    "ENDEREÇO",
    "QUANTIDADE DE FOLHAS",
]


# Ordem forçada por localização (quanto menor, mais acima).
# Exemplo: "document|s0|troot|r-|c-|p10": 1
LOCATION_ORDER_OVERRIDES: dict[str, int] = {
    # Preencha conforme necessário.
}
