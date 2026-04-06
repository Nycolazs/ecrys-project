from __future__ import annotations

import sys
from pathlib import Path

PROJECT_DISPLAY_NAME = "Engelinc - Documentos"
DEFAULT_TEMPLATE_NAME = "editado.docx"


def _is_frozen() -> bool:
    return getattr(sys, "frozen", False)


def _bundle_root() -> Path:
    """Diretório onde o PyInstaller extrai os arquivos empacotados (somente leitura)."""
    if _is_frozen():
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent.parent


def project_root() -> Path:
    """Diretório raiz para arquivos de saída e template (gravável).
    Em builds empacotados aponta para a pasta do executável.
    """
    if _is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent.parent


def default_template_path() -> Path:
    """Retorna o template padrão, copiando-o do bundle na primeira execução."""
    if _is_frozen():
        exe_dir = Path(sys.executable).resolve().parent
        template = exe_dir / DEFAULT_TEMPLATE_NAME
        if not template.exists():
            bundled = _bundle_root() / DEFAULT_TEMPLATE_NAME
            if bundled.exists():
                import shutil
                shutil.copy2(bundled, template)
        return template
    return project_root() / DEFAULT_TEMPLATE_NAME
