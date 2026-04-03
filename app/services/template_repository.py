from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from app.config import DEFAULT_TEMPLATE_NAME


@dataclass(frozen=True)
class TemplateReference:
    name: str
    path: Path


class TemplateRepository:
    def __init__(self, project_root: Path) -> None:
        self._project_root = project_root

    @property
    def default_template_path(self) -> Path:
        return self._project_root / DEFAULT_TEMPLATE_NAME

    def get_default_template(self) -> TemplateReference:
        path = self.default_template_path
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(
                f"Template '{DEFAULT_TEMPLATE_NAME}' was not found at project root: {path}"
            )
        return TemplateReference(name=DEFAULT_TEMPLATE_NAME, path=path)

    def copy_template_to(self, destination_path: Path) -> Path:
        template = self.get_default_template()
        destination_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(template.path, destination_path)
        return destination_path
