from __future__ import annotations

import shutil
import os
from pathlib import Path

import playwright


def main() -> int:
    package_root = Path(playwright.__file__).resolve().parent
    candidates = [
        package_root / "driver" / "package" / ".local-browsers",
        package_root / "driver" / "package" / "ms-playwright",
    ]
    env_browser_path = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "").strip()
    if env_browser_path and env_browser_path != "0":
        candidates.append(Path(env_browser_path))
    candidates.extend(
        [
            Path.home() / "AppData" / "Local" / "ms-playwright",
            Path.home() / "Library" / "Caches" / "ms-playwright",
            Path.home() / ".cache" / "ms-playwright",
        ]
    )
    source = next((path for path in candidates if path.exists()), None)
    if source is None:
        raise SystemExit("Playwright browser bundle not found after install.")

    root = Path(__file__).resolve().parent.parent
    dest = root / ".playwright-browsers"
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)

    allowed_prefixes = ("chromium", "ffmpeg")
    copied_any = False
    for item in source.iterdir():
        if not item.name.startswith(allowed_prefixes):
            continue
        copied_any = True
        target = dest / item.name
        if item.is_dir():
            shutil.copytree(item, target)
        else:
            shutil.copy2(item, target)

    if not copied_any:
        raise SystemExit(f"No supported Playwright browser runtimes found in {source}")

    print(f"Staged Playwright browsers from {source} to {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
