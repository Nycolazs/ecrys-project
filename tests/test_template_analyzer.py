from __future__ import annotations

from pathlib import Path

from app.services.template_analyzer import TemplateAnalyzer


def test_template_analyzer_detects_red_occurrences_and_logos(sample_template_path: Path) -> None:
    analyzer = TemplateAnalyzer()
    result = analyzer.analyze(sample_template_path)

    assert len(result.editable_occurrences) >= 4
    assert all(occ.text.strip() for occ in result.editable_occurrences)
    assert any(occ.text == "Condomínio Azul" for occ in result.editable_occurrences)
    assert any(occ.text == "10 folhas" for occ in result.editable_occurrences)
    assert len(result.logo_targets) >= 1
    assert any(target.purpose == "climate_chart" for target in result.body_image_targets)
    assert any(target.purpose == "croqui" for target in result.body_image_targets)


def test_analyze_real_root_template_when_available() -> None:
    root_template = Path(__file__).resolve().parent.parent / "editado.docx"
    if not root_template.exists():
        return

    analyzer = TemplateAnalyzer()
    result = analyzer.analyze(root_template)
    assert result.template_path == root_template
