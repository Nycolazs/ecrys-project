from __future__ import annotations

from pathlib import Path

import pytest
from docx import Document
from docx.shared import RGBColor
from PIL import Image


@pytest.fixture()
def sample_logos(tmp_path: Path) -> tuple[Path, Path, Path]:
    left_default = tmp_path / "left_default.png"
    right_fixed = tmp_path / "right_fixed.png"
    replacement = tmp_path / "replacement.jpg"

    Image.new("RGB", (220, 80), color=(200, 20, 20)).save(left_default, format="PNG")
    Image.new("RGB", (220, 80), color=(20, 20, 200)).save(right_fixed, format="PNG")
    Image.new("RGB", (220, 80), color=(20, 120, 20)).save(replacement, format="JPEG")

    return left_default, right_fixed, replacement


@pytest.fixture()
def sample_template_path(tmp_path: Path, sample_logos: tuple[Path, Path, Path]) -> Path:
    left_default, right_fixed, replacement = sample_logos

    doc = Document()
    header_table = doc.sections[0].header.add_table(rows=1, cols=2, width=doc.sections[0].page_width)
    header_table.cell(0, 0).paragraphs[0].add_run().add_picture(str(left_default))
    p_right = header_table.cell(0, 1).paragraphs[0]
    p_right.alignment = 2
    p_right.add_run().add_picture(str(right_fixed))

    p1 = doc.add_paragraph("Cliente: ")
    red1 = p1.add_run("Condom")
    red1.font.color.rgb = RGBColor(0xFF, 0x00, 0x00)
    red2 = p1.add_run("ínio Azul")
    red2.font.color.rgb = RGBColor(0xFF, 0x00, 0x00)

    p2 = doc.add_paragraph("Cidade: ")
    red3 = p2.add_run("Curitiba")
    red3.font.color.rgb = RGBColor(0xFF, 0x00, 0x00)

    p3 = doc.add_paragraph("Cliente repetido: ")
    red4 = p3.add_run("Condomínio Azul")
    red4.font.color.rgb = RGBColor(0xFF, 0x00, 0x00)

    p_img = doc.add_paragraph()
    p_img.add_run().add_picture(str(right_fixed))
    doc.add_paragraph("Gráfico 01 – Condição climática")
    doc.add_paragraph("(Fonte: exemplo local)")

    p_page_count = doc.add_paragraph("Encerramento: ")
    p_page_count.add_run("constando de ")
    yellow_num = p_page_count.add_run("10")
    yellow_num.font.color.rgb = RGBColor(0xFF, 0xC0, 0x00)
    yellow_suffix = p_page_count.add_run(" folhas")
    yellow_suffix.font.color.rgb = RGBColor(0xFF, 0xC0, 0x00)
    p_page_count.add_run(" digitadas.")

    p_dps = doc.add_paragraph()
    yellow_dps = p_dps.add_run(
        "É recomendável a instalação de DPS, dispositivo que promove uma proteção adequada "
        "aos aparelhos elétricos e eletrônicos."
    )
    yellow_dps.font.color.rgb = RGBColor(0xFF, 0xC0, 0x00)

    doc.add_paragraph("CROQUI")
    p_croqui = doc.add_paragraph()
    p_croqui.add_run().add_picture(str(replacement))
    doc.add_paragraph("Croqui 1 – Exemplo")
    doc.add_paragraph("REGISTRO FOTOGRÁFICO")

    fixed = doc.add_paragraph("Texto fixo que deve ser preservado")
    fixed.style = doc.styles["Normal"]

    template_path = tmp_path / "editado.docx"
    doc.save(template_path)
    return template_path
