# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec para o Ecry's Project — build macOS standalone (.app bundle)."""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

block_cipher = None

ROOT = Path(SPECPATH)
PLAYWRIGHT_BROWSER_DIR = ROOT / ".playwright-browsers"

playwright_datas = collect_data_files(
    "playwright",
    excludes=["**/.local-browsers/**", "**/ms-playwright/**"],
)
playwright_hiddenimports = collect_submodules("playwright")
pyside6_datas = collect_data_files("PySide6")
pyside6_binaries = collect_dynamic_libs("PySide6")
cairosvg_datas = collect_data_files("cairosvg")
cairosvg_hiddenimports = collect_submodules("cairosvg")
pillow_datas = collect_data_files("PIL")
# macOS: não empacota o Chromium no .app — o codesign do macOS rejeita
# bundles aninhados. O usuário instala via `playwright install chromium`
# e o runtime hook aponta para ~/Library/Caches/ms-playwright.
staged_playwright_browsers: list = []

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[*pyside6_binaries],
    datas=[
        # Template padrão (copiado para a pasta do app na 1ª execução)
        (str(ROOT / "editado.docx"), "."),
        # Código da app (para hot-reload de config em dev; no frozen é ignorado)
        (str(ROOT / "app"), "app"),
        *playwright_datas,
        *pyside6_datas,
        *cairosvg_datas,
        *pillow_datas,
        *staged_playwright_browsers,
    ],
    hiddenimports=[
        # PySide6
        "PySide6.QtCore",
        "PySide6.QtGui",
        "PySide6.QtWidgets",
        "PySide6.QtPdf",
        "PySide6.QtPdfWidgets",
        "PySide6.QtSvg",
        "PySide6.QtNetwork",
        # python-docx / lxml
        "docx",
        "docx.oxml",
        "docx.oxml.ns",
        "lxml",
        "lxml.etree",
        "lxml._elementpath",
        # PDF / imagem
        "pypdf",
        "PIL",
        "PIL.Image",
        "PIL.PngImagePlugin",
        "PIL.JpegImagePlugin",
        "numpy",
        "numpy.lib.format",
        # Playwright
        "playwright",
        "playwright.sync_api",
        # cairosvg (opcional — SVG upload)
        "cairosvg",
        *playwright_hiddenimports,
        *cairosvg_hiddenimports,
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[
        str(ROOT / "scripts" / "hooks" / "runtime_hook_playwright.py"),
    ],
    excludes=[
        "tkinter",
        "matplotlib",
        "scipy",
        "IPython",
        "jupyter",
        "notebook",
    ],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="EcrysProject",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,          # UPX não disponível por padrão no macOS
    console=False,
    icon=None,          # substitua por "assets/icon.icns" se tiver ícone
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="EcrysProject",
)

app = BUNDLE(
    coll,
    name="EcrysProject.app",
    icon=None,          # substitua por "assets/icon.icns" se tiver ícone
    bundle_identifier="com.ecrys.project",
    info_plist={
        "CFBundleDisplayName": "Ecry's Project",
        "CFBundleShortVersionString": "1.0.0",
        "CFBundleVersion": "1.0.0",
        "NSHighResolutionCapable": True,
        "NSRequiresAquaSystemAppearance": False,  # suporta dark mode
    },
)
