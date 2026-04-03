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
        bundle_root / "playwright_browsers",
        bundle_root / "playwright" / "driver" / "package" / ".local-browsers",
        bundle_root / "playwright" / "driver" / "package" / "ms-playwright",
    )
    for candidate in candidates:
        if candidate.exists():
            os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(candidate))
            break
