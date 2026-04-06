# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec para o Engelinc - Documentos — build Windows standalone."""

import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

block_cipher = None

ROOT = Path(SPECPATH)
PLAYWRIGHT_BROWSER_DIR = ROOT / ".playwright-browsers"
INCLUDE_WEATHERSPARK = os.environ.get("ENGELINC_BUNDLE_WEATHERSPARK", "0") == "1"

if INCLUDE_WEATHERSPARK:
    playwright_datas = collect_data_files(
        "playwright",
        excludes=["**/.local-browsers/**", "**/ms-playwright/**"],
    )
    playwright_hiddenimports = collect_submodules("playwright")
else:
    playwright_datas = []
    playwright_hiddenimports = []
pyside6_datas = collect_data_files("PySide6")
pyside6_binaries = collect_dynamic_libs("PySide6")
cairosvg_datas = collect_data_files("cairosvg")
cairosvg_hiddenimports = collect_submodules("cairosvg")
pillow_datas = collect_data_files("PIL")
staged_playwright_browsers = (
    [(str(PLAYWRIGHT_BROWSER_DIR), "playwright_browsers")]
    if INCLUDE_WEATHERSPARK and PLAYWRIGHT_BROWSER_DIR.exists()
    else []
)

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[*pyside6_binaries],
    datas=[
        # Template padrão (copiado para a pasta do exe na 1ª execução)
        (str(ROOT / "editado.docx"), "."),
        (str(ROOT / "assets" / "LEIA-ME-Windows.txt"), "."),
        (str(ROOT / "logo.png"), "."),
        (str(ROOT / "assets" / "engelinc-dock.png"), "assets"),
        (str(ROOT / "assets" / "engelinc-dock.ico"), "assets"),
        (str(ROOT / "assets" / "engelinc-rounded.png"), "assets"),
        (str(ROOT / "assets" / "engelinc-rounded.ico"), "assets"),
        (str(ROOT / "assets" / "engelinc-logo.png"), "assets"),
        (str(ROOT / "assets" / "engelinc-logo.ico"), "assets"),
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
        # Playwright
        # cairosvg (opcional — SVG upload)
        "cairosvg",
        *(
            [
                "numpy",
                "numpy.lib.format",
                "playwright",
                "playwright.sync_api",
            ]
            if INCLUDE_WEATHERSPARK
            else []
        ),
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
    name="EngelincDocumentos",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,      # sem janela de console
    icon=str(ROOT / "assets" / "engelinc-dock.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="EngelincDocumentos",
)
