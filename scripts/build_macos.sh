#!/usr/bin/env bash
set -euo pipefail

echo "============================================================"
echo " Engelinc - Documentos — Build macOS Standalone"
echo "============================================================"
echo

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
VENV_DIR="$ROOT/venv_build"
DIST_DIR="$ROOT/dist"

# ── Detecta Python ──────────────────────────────────────────────
if ! command -v python3 &>/dev/null; then
    echo "[ERRO] python3 não encontrado no PATH."
    echo "       Instale via https://www.python.org ou via Homebrew: brew install python"
    exit 1
fi
echo "[OK] $(python3 --version) detectado"

# ── Cria / ativa venv ───────────────────────────────────────────
if [ ! -f "$VENV_DIR/bin/activate" ]; then
    echo "[..] Criando ambiente virtual em venv_build ..."
    python3 -m venv "$VENV_DIR"
fi

# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"
echo "[OK] Ambiente virtual ativado"

# ── Instala dependências ─────────────────────────────────────────
echo "[..] Instalando dependências ..."
pip install --upgrade pip setuptools wheel --quiet
pip install \
    "PySide6>=6.7.0" \
    "python-docx>=1.1.2" \
    "lxml>=5.2.0" \
    "Pillow>=10.4.0" \
    "pypdf>=4.2.0" \
    "docx2pdf>=0.1.8" \
    "cairosvg>=2.7.1" \
    "pyinstaller>=6.0" \
    "pyinstaller-hooks-contrib>=2024.0" \
    "playwright>=1.44.0" \
    "numpy>=1.26.0" \
    --quiet
echo "[OK] Dependências instaladas"

# ── Instala browser do Playwright ────────────────────────────────
echo "[..] Instalando Chromium para o Playwright ..."
if ! python3 -m playwright install chromium; then
    echo "[AVISO] Não foi possível instalar o Chromium automaticamente."
    echo "        Execute manualmente: playwright install chromium"
fi

# ── Copia browsers do Playwright para staging do PyInstaller ─────
echo "[..] Preparando Chromium para empacotamento ..."
python3 "$SCRIPT_DIR/stage_playwright_browsers.py"

# ── Build com PyInstaller ────────────────────────────────────────
echo "[..] Gerando build com PyInstaller ..."
pyinstaller "$ROOT/engelinc-macos.spec" \
    --distpath "$DIST_DIR" \
    --workpath "$ROOT/build_work" \
    --noconfirm

# ── Copia o template para dentro do .app ────────────────────────
APP_DIR="$DIST_DIR/Engelinc - Documentos.app"
APP_CONTENTS="$APP_DIR/Contents/MacOS"

if [ -f "$ROOT/editado.docx" ] && [ -d "$APP_CONTENTS" ]; then
    cp -f "$ROOT/editado.docx" "$APP_CONTENTS/"
    echo "[OK] Template copiado para o .app"
fi

# ── Resultado ────────────────────────────────────────────────────
echo
echo "============================================================"
echo " Build concluído!"
echo " Pasta de saída: $DIST_DIR"
echo
echo " Para distribuir: compacte com"
echo "   cd dist && zip -r 'Engelinc-Documentos-macOS.zip' 'Engelinc - Documentos.app'"
echo
echo " IMPORTANTE:"
echo " - O DOCX funciona sem Python instalado."
echo " - A prévia em PDF depende do LibreOffice instalado:"
echo "   /Applications/LibreOffice.app"
echo "============================================================"
echo

open "$DIST_DIR"
