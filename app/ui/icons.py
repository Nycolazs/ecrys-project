from __future__ import annotations

from pathlib import Path
import sys

from PySide6.QtGui import QIcon, QPixmap


def _resource_paths(project_root: Path) -> list[Path]:
    paths = [project_root, project_root / "assets"]
    if getattr(sys, "frozen", False):
        resources = project_root.parent / "Resources"
        paths.extend([resources, resources / "assets"])
    return paths


def _iter_candidates(project_root: Path, filenames: list[str]) -> list[Path]:
    candidates: list[Path] = []
    for base in _resource_paths(project_root):
        for name in filenames:
            candidates.append(base / name)
    return candidates


def app_icon(project_root: Path) -> QIcon:
    """Return the application icon for dock/taskbar/window usage."""
    filenames = [
        "engelinc-dock.png",
        "engelinc-dock.ico",
        "engelinc-dock.icns",
        "logo.png",
        "engelinc-logo.png",
        "engelinc-rounded.png",
    ]
    for path in _iter_candidates(project_root, filenames):
        if path.exists():
            return QIcon(str(path))
    return QIcon()


def brand_pixmap(project_root: Path) -> QPixmap:
    """Return the clean brand artwork for use inside the interface."""
    filenames = [
        "logo.png",
        "engelinc-dock.png",
        "engelinc-logo.png",
    ]
    for path in _iter_candidates(project_root, filenames):
        pixmap = QPixmap(str(path))
        if not pixmap.isNull():
            return pixmap
    return QPixmap()
