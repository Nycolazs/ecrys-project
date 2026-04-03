from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.shared import RGBColor
from PIL import Image

from app.models.entities import GenerationRequest
from app.services.doc_generator import DocGenerator
from app.services.doc_generator import _w
from app.services.field_extractor import FieldExtractor
from app.services.field_mapper import FieldMapper
from app.services.image_replacer import ImageReplacer
from app.services.pdf_exporter import PdfExporter
from app.services.template_analyzer import TemplateAnalyzer
from app.services.template_repository import TemplateRepository


def _prepare(tmp_path: Path, sample_template_path: Path):
    root = tmp_path / "project"
    root.mkdir()
    template = root / "editado.docx"
    template.write_bytes(sample_template_path.read_bytes())

    repo = TemplateRepository(root)
    analysis = TemplateAnalyzer().analyze(template)
    fields = FieldMapper().map_fields(template, FieldExtractor().extract(analysis))
    generator = DocGenerator(repo, ImageReplacer(), PdfExporter())
    return root, analysis, fields, generator


def test_generation_replaces_only_editable_content_and_preserves_fixed_text(
    tmp_path: Path,
    sample_template_path: Path,
) -> None:
    root, analysis, fields, generator = _prepare(tmp_path, sample_template_path)

    first = fields[0]
    values = {field.field_id: field.value for field in fields}
    values[first.field_id] = "Novo Valor"

    request = GenerationRequest(
        template_path=analysis.template_path,
        output_docx_path=root / "output" / "result.docx",
        field_values=values,
        linked_groups={},
    )
    result = generator.generate(analysis, fields, request)

    generated = Document(result.docx_path)
    all_text = "\n".join(p.text for p in generated.paragraphs)
    assert "Novo Valor" in all_text
    assert "Texto fixo que deve ser preservado" in all_text


def test_generation_repeated_field_updates_all_occurrences(
    tmp_path: Path,
    sample_template_path: Path,
) -> None:
    root, analysis, fields, generator = _prepare(tmp_path, sample_template_path)
    repeated_field = next(field for field in fields if field.occurrence_count > 1)

    values = {field.field_id: field.value for field in fields}
    values[repeated_field.field_id] = "Cliente Atualizado"

    request = GenerationRequest(
        template_path=analysis.template_path,
        output_docx_path=root / "output" / "repeated.docx",
        field_values=values,
        linked_groups={},
    )
    result = generator.generate(analysis, fields, request)
    generated_doc = Document(result.docx_path)
    generated_text = "\n".join(p.text for p in generated_doc.paragraphs)
    assert generated_text.count("Cliente Atualizado") >= 2


def test_generation_replaces_climate_chart_image(
    tmp_path: Path,
    sample_template_path: Path,
    sample_logos: tuple[Path, Path, Path],
) -> None:
    _, _, replacement_logo = sample_logos
    root, analysis, fields, generator = _prepare(tmp_path, sample_template_path)

    chart_target = next((t for t in analysis.body_image_targets if t.purpose == "climate_chart"), None)
    assert chart_target is not None

    source_doc = Document(analysis.template_path)
    source_blob = source_doc.part.related_parts[chart_target.rel_id].blob

    request = GenerationRequest(
        template_path=analysis.template_path,
        output_docx_path=root / "output" / "chart_replaced.docx",
        field_values={field.field_id: field.value for field in fields},
        linked_groups={},
        replacement_chart_path=replacement_logo,
    )
    result = generator.generate(analysis, fields, request)

    out_doc = Document(result.docx_path)
    out_blob = out_doc.part.related_parts[chart_target.rel_id].blob
    assert out_blob != source_blob


def test_generation_clears_croqui_image_by_default(
    tmp_path: Path,
    sample_template_path: Path,
) -> None:
    root, analysis, fields, generator = _prepare(tmp_path, sample_template_path)

    croqui_target = next((t for t in analysis.body_image_targets if t.purpose == "croqui"), None)
    assert croqui_target is not None

    source_doc = Document(analysis.template_path)
    source_blob = source_doc.part.related_parts[croqui_target.rel_id].blob

    request = GenerationRequest(
        template_path=analysis.template_path,
        output_docx_path=root / "output" / "croqui_cleared.docx",
        field_values={field.field_id: field.value for field in fields},
        linked_groups={},
    )
    result = generator.generate(analysis, fields, request)

    out_doc = Document(result.docx_path)
    out_blob = out_doc.part.related_parts[croqui_target.rel_id].blob
    assert out_blob != source_blob


def test_generation_replaces_croqui_image_when_uploaded(
    tmp_path: Path,
    sample_template_path: Path,
    sample_logos: tuple[Path, Path, Path],
) -> None:
    _, replacement_logo, _ = sample_logos
    root, analysis, fields, generator = _prepare(tmp_path, sample_template_path)

    croqui_target = next((t for t in analysis.body_image_targets if t.purpose == "croqui"), None)
    assert croqui_target is not None

    source_doc = Document(analysis.template_path)
    source_blob = source_doc.part.related_parts[croqui_target.rel_id].blob

    request = GenerationRequest(
        template_path=analysis.template_path,
        output_docx_path=root / "output" / "croqui_replaced.docx",
        field_values={field.field_id: field.value for field in fields},
        linked_groups={},
        replacement_croqui_path=replacement_logo,
    )
    result = generator.generate(analysis, fields, request)

    out_doc = Document(result.docx_path)
    out_blob = out_doc.part.related_parts[croqui_target.rel_id].blob
    assert out_blob != source_blob


def test_generation_updates_page_count_text_and_sets_black_color(
    tmp_path: Path,
    sample_template_path: Path,
    monkeypatch,
) -> None:
    root, analysis, fields, generator = _prepare(tmp_path, sample_template_path)

    monkeypatch.setattr(generator, "_calculate_doc_page_count", lambda _docx_path: (14, None))

    request = GenerationRequest(
        template_path=analysis.template_path,
        output_docx_path=root / "output" / "page_count.docx",
        field_values={field.field_id: field.value for field in fields},
        linked_groups={},
    )
    result = generator.generate(analysis, fields, request)

    generated_doc = Document(result.docx_path)
    target_paragraph = next(paragraph for paragraph in generated_doc.paragraphs if "folhas" in paragraph.text.lower())

    assert "14 folhas digitadas" in target_paragraph.text
    colored_runs = [run for run in target_paragraph.runs if run.text.strip()]
    assert any(run.text == "14 folhas" for run in colored_runs)
    assert all(run.font.color.rgb == RGBColor(0x00, 0x00, 0x00) for run in colored_runs if "folhas" in run.text or "14" in run.text)


def test_generation_still_outputs_docx_when_pdf_backend_is_unavailable(
    tmp_path: Path,
    sample_template_path: Path,
    monkeypatch,
) -> None:
    root, analysis, fields, generator = _prepare(tmp_path, sample_template_path)

    monkeypatch.setattr(generator._pdf_exporter, "is_available", lambda: False)
    monkeypatch.setattr(generator._pdf_exporter, "available_backend", lambda: None)

    request = GenerationRequest(
        template_path=analysis.template_path,
        output_docx_path=root / "output" / "docx_only.docx",
        field_values={field.field_id: field.value for field in fields},
        linked_groups={},
        export_pdf=True,
    )
    result = generator.generate(analysis, fields, request)

    assert result.docx_path.exists()
    assert result.pdf_path is None
    assert any("Conversão local para PDF indisponível" in warning for warning in result.warnings)


def test_generation_hides_dps_paragraph_by_default(
    tmp_path: Path,
    sample_template_path: Path,
) -> None:
    root, analysis, fields, generator = _prepare(tmp_path, sample_template_path)

    request = GenerationRequest(
        template_path=analysis.template_path,
        output_docx_path=root / "output" / "dps_hidden.docx",
        field_values={field.field_id: field.value for field in fields},
        linked_groups={},
    )
    result = generator.generate(analysis, fields, request)

    generated_doc = Document(result.docx_path)
    all_text = "\n".join(p.text for p in generated_doc.paragraphs)
    assert "instalação de DPS" not in all_text


def test_generation_keeps_dps_paragraph_when_switch_is_enabled_and_sets_black_color(
    tmp_path: Path,
    sample_template_path: Path,
) -> None:
    root, analysis, fields, generator = _prepare(tmp_path, sample_template_path)

    request = GenerationRequest(
        template_path=analysis.template_path,
        output_docx_path=root / "output" / "dps_enabled.docx",
        field_values={field.field_id: field.value for field in fields},
        linked_groups={},
        switch_values={"dps_text": True},
    )
    result = generator.generate(analysis, fields, request)

    generated_doc = Document(result.docx_path)
    target_paragraph = next(
        paragraph for paragraph in generated_doc.paragraphs if "instalação de DPS" in paragraph.text
    )

    assert "instalação de DPS" in target_paragraph.text
    colored_runs = [run for run in target_paragraph.runs if run.text.strip()]
    assert all(run.font.color.rgb == RGBColor(0x00, 0x00, 0x00) for run in colored_runs)


def test_generation_replaces_legacy_company_name_globally_and_preserves_case(tmp_path: Path) -> None:
    template = tmp_path / "editado.docx"

    doc = Document()
    upper = doc.add_paragraph("Cliente: ")
    upper_run = upper.add_run("LA PLACE CONDOMINIUM")
    upper_run.font.color.rgb = RGBColor(0xFF, 0x00, 0x00)
    doc.add_paragraph("Empreendimento la place condominium liberado.")
    doc.save(template)

    root, analysis, fields, generator = _prepare(tmp_path, template)
    company_field = next(field for field in fields if field.value == "LA PLACE CONDOMINIUM")

    values = {field.field_id: field.value for field in fields}
    values[company_field.field_id] = "Nova Empresa Ltda"

    request = GenerationRequest(
        template_path=analysis.template_path,
        output_docx_path=root / "output" / "company_name.docx",
        field_values=values,
        linked_groups={},
    )
    result = generator.generate(analysis, fields, request)

    generated_doc = Document(result.docx_path)
    paragraph_texts = [paragraph.text for paragraph in generated_doc.paragraphs]

    assert "Cliente: NOVA EMPRESA LTDA" in paragraph_texts
    assert "Empreendimento nova empresa ltda liberado." in paragraph_texts
    assert all("LA PLACE CONDOMINIUM" not in text for text in paragraph_texts)
    assert all("la place condominium" not in text for text in paragraph_texts)


def test_generation_replaces_legacy_company_address_globally_from_single_field(tmp_path: Path) -> None:
    template = tmp_path / "editado.docx"

    doc = Document()
    address_field_paragraph = doc.add_paragraph("Endereço: ")
    address_run = address_field_paragraph.add_run("RUA BENTO ALBUQUERQUE, S/N, PAPICU, FORTALEZA/CE")
    address_run.font.color.rgb = RGBColor(0xFF, 0x00, 0x00)
    doc.add_paragraph("Localizado na Rua Bento Albuquerque, 2300, Papicu, Fortaleza/CE.")
    doc.save(template)

    root, analysis, fields, generator = _prepare(tmp_path, template)
    address_field = next(
        field for field in fields if field.value == "RUA BENTO ALBUQUERQUE, S/N, PAPICU, FORTALEZA/CE"
    )

    values = {field.field_id: field.value for field in fields}
    values[address_field.field_id] = "Avenida Brasil, 123, Centro, Fortaleza/CE"

    request = GenerationRequest(
        template_path=analysis.template_path,
        output_docx_path=root / "output" / "company_address.docx",
        field_values=values,
        linked_groups={},
    )
    result = generator.generate(analysis, fields, request)

    generated_doc = Document(result.docx_path)
    paragraph_texts = [paragraph.text for paragraph in generated_doc.paragraphs]

    assert "Endereço: AVENIDA BRASIL, 123, CENTRO, FORTALEZA/CE" in paragraph_texts
    assert "Localizado na Avenida Brasil, 123, Centro, Fortaleza/CE." in paragraph_texts
    assert all("BENTO ALBUQUERQUE" not in text for text in paragraph_texts)


def test_photo_gallery_places_counter_above_images_and_centers_last_slot(tmp_path: Path) -> None:
    a_blip = "{http://schemas.openxmlformats.org/drawingml/2006/main}blip"
    wp_extent = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}extent"

    def text_of(elem) -> str:
        return "".join(t.text or "" for t in elem.iter(_w("t"))).strip()

    root = tmp_path / "project"
    root.mkdir()

    placeholder = root / "placeholder.jpg"
    Image.new("RGB", (900, 700), color=(180, 180, 180)).save(placeholder, format="JPEG")

    photo_paths: list[Path] = []
    for idx in range(3):
        photo_path = root / f"photo_{idx + 1}.jpg"
        Image.new("RGB", (900, 700), color=(60 * (idx + 1), 80, 120)).save(photo_path, format="JPEG")
        photo_paths.append(photo_path)

    template_path = root / "editado.docx"
    doc = Document()
    doc.add_paragraph("REGISTRO FOTOGRÁFICO")
    gallery = doc.add_table(rows=4, cols=2)

    gallery.cell(0, 0).paragraphs[0].add_run().add_picture(str(placeholder))
    gallery.cell(0, 1).paragraphs[0].add_run().add_picture(str(placeholder))
    gallery.cell(2, 0).paragraphs[0].add_run().add_picture(str(placeholder))

    gallery.cell(1, 0).paragraphs[0].text = "Imagem 01 – Placeholder"
    gallery.cell(1, 0).add_paragraph("(Legenda antiga 01)")
    gallery.cell(1, 1).paragraphs[0].text = "Imagem 02 – Placeholder"
    gallery.cell(1, 1).add_paragraph("(Legenda antiga 02)")
    gallery.cell(3, 0).paragraphs[0].text = "Imagem 03 – Placeholder"
    gallery.cell(3, 0).add_paragraph("(Legenda antiga 03)")

    doc.save(template_path)

    generator = DocGenerator(TemplateRepository(root), ImageReplacer(), PdfExporter())
    working_doc = Document(template_path)
    generator._apply_photo_records_gallery(
        working_doc,
        [
            {"photo_path": str(photo_paths[0]), "description": "Primeira foto"},
            {"photo_path": str(photo_paths[1]), "description": "Segunda foto"},
            {"photo_path": str(photo_paths[2]), "description": "Terceira foto"},
        ],
    )

    output_path = root / "gallery_output.docx"
    working_doc.save(output_path)
    reloaded = Document(output_path)
    table = reloaded.tables[0]._tbl
    rows = list(table.findall(f"./{_w('tr')}"))
    p_path = f"./{_w('p')}"

    assert len([cell for cell in rows[2] if cell.tag == _w("tc")]) == 1

    image_cells = [
        [cell for cell in rows[0] if cell.tag == _w("tc")][0],
        [cell for cell in rows[0] if cell.tag == _w("tc")][1],
        [cell for cell in rows[2] if cell.tag == _w("tc")][0],
    ]
    caption_cells = [
        [cell for cell in rows[1] if cell.tag == _w("tc")][0],
        [cell for cell in rows[1] if cell.tag == _w("tc")][1],
        [cell for cell in rows[3] if cell.tag == _w("tc")][0],
    ]

    image_extents: list[tuple[str, str]] = []
    for cell in image_cells:
        paragraphs = [para for para in cell.findall(f"./{_w('p')}")]
        image_para = next(para for para in paragraphs if any(True for _ in para.iter(a_blip)))
        jc = image_para.find(f"{_w('pPr')}/{_w('jc')}")
        assert jc is not None
        assert jc.get(_w("val")) == "center"
        extent = image_para.find(f".//{wp_extent}")
        assert extent is not None
        image_extents.append((str(extent.get('cx')), str(extent.get('cy'))))

    assert len(set(image_extents)) == 1

    assert [[text_of(para) for para in cell.findall(p_path)] for cell in caption_cells] == [
        ["Imagem 1", "(Primeira foto)"],
        ["Imagem 2", "(Segunda foto)"],
        ["Imagem 3", "(Terceira foto)"],
    ]

    for image_cell, caption_cell in zip(image_cells, caption_cells):
        image_para = next(para for para in image_cell.findall(p_path) if any(True for _ in para.iter(a_blip)))
        caption_para = [para for para in caption_cell.findall(p_path)][0]
        description_para = [para for para in caption_cell.findall(p_path)][1]
        image_indent = image_para.find(f"{_w('pPr')}/{_w('ind')}")
        caption_indent = caption_para.find(f"{_w('pPr')}/{_w('ind')}")
        description_indent = description_para.find(f"{_w('pPr')}/{_w('ind')}")
        assert image_indent is None
        assert caption_indent is not None
        assert description_indent is not None
        assert caption_indent.get(_w("left")) == description_indent.get(_w("left"))
        assert caption_indent.get(_w("right")) == description_indent.get(_w("right"))


def test_photo_gallery_is_blank_when_no_photo_records_are_provided(tmp_path: Path) -> None:
    a_blip = "{http://schemas.openxmlformats.org/drawingml/2006/main}blip"

    root = tmp_path / "project"
    root.mkdir()

    placeholder = root / "placeholder.jpg"
    Image.new("RGB", (900, 700), color=(180, 180, 180)).save(placeholder, format="JPEG")

    template_path = root / "editado.docx"
    doc = Document()
    doc.add_paragraph("REGISTRO FOTOGRÁFICO")
    gallery = doc.add_table(rows=4, cols=2)
    gallery.cell(0, 0).paragraphs[0].add_run().add_picture(str(placeholder))
    gallery.cell(0, 1).paragraphs[0].add_run().add_picture(str(placeholder))
    gallery.cell(2, 0).paragraphs[0].add_run().add_picture(str(placeholder))
    gallery.cell(1, 0).paragraphs[0].text = "Imagem 08"
    gallery.cell(1, 0).add_paragraph("(Torres Tulip e Viollet)")
    gallery.cell(1, 1).paragraphs[0].text = "Imagem 09"
    gallery.cell(1, 1).add_paragraph("(Torres Tulip e Viollet)")
    gallery.cell(3, 0).paragraphs[0].text = "Imagem 10"
    gallery.cell(3, 0).add_paragraph("(Torres Tulip e Violet)")
    doc.save(template_path)

    generator = DocGenerator(TemplateRepository(root), ImageReplacer(), PdfExporter())
    working_doc = Document(template_path)
    generator._apply_photo_records_gallery(working_doc, [])

    output_path = root / "gallery_blank.docx"
    working_doc.save(output_path)
    reloaded = Document(output_path)
    table = reloaded.tables[0]._tbl

    assert not list(table.iter(a_blip))
    assert "".join(t.text or "" for t in table.iter(_w("t"))).strip() == ""


def test_photo_gallery_inserts_page_break_before_second_gallery_page(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()

    placeholder = root / "placeholder.jpg"
    Image.new("RGB", (900, 700), color=(180, 180, 180)).save(placeholder, format="JPEG")

    photo_paths: list[Path] = []
    for idx in range(5):
        photo_path = root / f"photo_{idx + 1}.jpg"
        Image.new("RGB", (900, 700), color=(30 * (idx + 1), 80, 120)).save(photo_path, format="JPEG")
        photo_paths.append(photo_path)

    template_path = root / "editado.docx"
    doc = Document()
    doc.add_paragraph("REGISTRO FOTOGRÁFICO")
    gallery = doc.add_table(rows=4, cols=2)
    gallery.cell(0, 0).paragraphs[0].add_run().add_picture(str(placeholder))
    gallery.cell(0, 1).paragraphs[0].add_run().add_picture(str(placeholder))
    gallery.cell(2, 0).paragraphs[0].add_run().add_picture(str(placeholder))
    gallery.cell(1, 0).paragraphs[0].text = "Imagem 01 – Placeholder"
    gallery.cell(1, 0).add_paragraph("(Legenda antiga 01)")
    gallery.cell(1, 1).paragraphs[0].text = "Imagem 02 – Placeholder"
    gallery.cell(1, 1).add_paragraph("(Legenda antiga 02)")
    gallery.cell(3, 0).paragraphs[0].text = "Imagem 03 – Placeholder"
    gallery.cell(3, 0).add_paragraph("(Legenda antiga 03)")
    doc.save(template_path)

    generator = DocGenerator(TemplateRepository(root), ImageReplacer(), PdfExporter())
    working_doc = Document(template_path)
    generator._apply_photo_records_gallery(
        working_doc,
        [
            {"photo_path": str(photo_paths[0]), "description": "Foto 1"},
            {"photo_path": str(photo_paths[1]), "description": "Foto 2"},
            {"photo_path": str(photo_paths[2]), "description": "Foto 3"},
            {"photo_path": str(photo_paths[3]), "description": "Foto 4"},
            {"photo_path": str(photo_paths[4]), "description": "Foto 5"},
        ],
    )

    body = list(working_doc.element.body)
    gallery_tables = [elem for elem in body if elem.tag == _w("tbl")]
    assert len(gallery_tables) == 2

    second_table = gallery_tables[1]
    previous = second_table.getprevious()
    assert previous is not None
    assert previous.tag == _w("p")
    page_breaks = list(previous.iter(_w("br")))
    assert any(item.get(_w("type")) == "page" for item in page_breaks)
