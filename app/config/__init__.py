"""Application configuration package.

Submodules:
- paths: path resolution for frozen/dev environments
- field_overrides: field label and order customization
- ui_fields: editable fields UI configuration (EDITABLE_ITEMS)
"""

from app.config.paths import (
    DEFAULT_TEMPLATE_NAME,
    PROJECT_DISPLAY_NAME,
    default_template_path,
    project_root,
)

__all__ = [
    "DEFAULT_TEMPLATE_NAME",
    "PROJECT_DISPLAY_NAME",
    "default_template_path",
    "project_root",
]
