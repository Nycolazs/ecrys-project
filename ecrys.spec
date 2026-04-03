# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec para o Ecry's Project — build Windows standalone."""

import sys
from pathlib import Path

block_cipher = None

ROOT = Path(SPECPATH)

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[
        # Template padrão (copiado para a pasta do exe na 1ª execução)
        (str(ROOT / "editado.docx"), "."),
        # Código da app (para hot-reload de config em dev; no frozen é ignorado)
        (str(ROOT / "app"), "app"),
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
        "numpy.core._methods",
        "numpy.lib.format",
        # Playwright (opcional — browser instalado separadamente)
        "playwright",
        "playwright.sync_api",
        # cairosvg (opcional — SVG upload)
        "cairosvg",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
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
    upx=True,
    console=False,      # sem janela de console
    icon=None,          # substitua por "assets/icon.ico" se tiver ícone
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="EcrysProject",
)
