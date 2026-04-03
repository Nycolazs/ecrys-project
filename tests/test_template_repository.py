from __future__ import annotations

from pathlib import Path

from app.services.template_repository import TemplateRepository


def test_template_repository_loads_editado_from_root(tmp_path: Path, sample_template_path: Path) -> None:
    project_root = tmp_path
    target = project_root / "editado.docx"
    target.write_bytes(sample_template_path.read_bytes())

    repo = TemplateRepository(project_root)
    ref = repo.get_default_template()

    assert ref.name == "editado.docx"
    assert ref.path == target
    assert ref.path.exists()
