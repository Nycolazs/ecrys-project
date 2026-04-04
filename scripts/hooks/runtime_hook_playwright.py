from __future__ import annotations

import os
import sys
from pathlib import Path


def _bundle_root() -> Path:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base)
    return Path(sys.executable).resolve().parent


if getattr(sys, "frozen", False):
    bundle_root = _bundle_root()
    candidates = (
        # Windows / Linux: browsers empacotados junto com o executável
        bundle_root / "playwright_browsers",
        bundle_root / "playwright" / "driver" / "package" / ".local-browsers",
        bundle_root / "playwright" / "driver" / "package" / "ms-playwright",
        # macOS: instalação via `playwright install chromium` no sistema
        Path.home() / "Library" / "Caches" / "ms-playwright",
        # Linux / WSL
        Path.home() / ".cache" / "ms-playwright",
        # Windows fallback
        Path.home() / "AppData" / "Local" / "ms-playwright",
    )
    for candidate in candidates:
        if candidate.exists():
            os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(candidate))
            break
