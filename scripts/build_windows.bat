@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul

echo ============================================================
echo  Ecry's Project — Build Windows Standalone
echo ============================================================
echo.

:: ── Detecta Python ──────────────────────────────────────────
where python >nul 2>&1
if errorlevel 1 (
    echo [ERRO] Python nao encontrado no PATH.
    echo        Instale Python 3.11+ em https://www.python.org e marque
    echo        "Add Python to PATH" durante a instalacao.
    pause & exit /b 1
)

for /f "tokens=*" %%v in ('python --version 2^>^&1') do set PYVER=%%v
echo [OK] %PYVER% detectado

:: ── Cria / ativa venv ───────────────────────────────────────
set VENV_DIR=%~dp0..\venv_build
if not exist "%VENV_DIR%\Scripts\activate.bat" (
    echo [..] Criando ambiente virtual em venv_build ...
    python -m venv "%VENV_DIR%"
    if errorlevel 1 ( echo [ERRO] Falha ao criar venv & pause & exit /b 1 )
)

call "%VENV_DIR%\Scripts\activate.bat"
echo [OK] Ambiente virtual ativado

:: ── Instala dependencias ────────────────────────────────────
echo [..] Instalando dependencias ...
pip install --upgrade pip --quiet
pip install -r "%~dp0..\requirements.txt" --quiet
pip install pyinstaller pyinstaller-hooks-contrib playwright numpy --quiet
if errorlevel 1 ( echo [ERRO] Falha ao instalar dependencias & pause & exit /b 1 )
echo [OK] Dependencias instaladas

:: ── Instala browser do Playwright ───────────────────────────
echo [..] Instalando Chromium para o Playwright ...
set PLAYWRIGHT_BROWSERS_PATH=0
python -m playwright install chromium
if errorlevel 1 (
    echo [AVISO] Nao foi possivel instalar o Chromium automaticamente.
    echo         Execute manualmente: playwright install chromium
)

:: ── Copia browsers do Playwright para staging do PyInstaller ──
echo [..] Preparando Chromium do Playwright para empacotamento ...
python "%~dp0stage_playwright_browsers.py"
if errorlevel 1 (
    echo [ERRO] Falha ao preparar o Chromium do Playwright
    pause & exit /b 1
)

:: ── Build com PyInstaller ───────────────────────────────────
set SPEC_FILE=%~dp0..\ecrys.spec
set DIST_DIR=%~dp0..\dist

echo [..] Gerando build com PyInstaller ...
pyinstaller "%SPEC_FILE%" --distpath "%DIST_DIR%" --workpath "%~dp0..\build_work" --noconfirm
if errorlevel 1 ( echo [ERRO] PyInstaller falhou & pause & exit /b 1 )

:: ── Copia o template para a pasta de distribuicao ───────────
set OUTPUT_DIR=%DIST_DIR%\EcrysProject
if exist "%~dp0..\editado.docx" (
    copy /y "%~dp0..\editado.docx" "%OUTPUT_DIR%\" >nul
    echo [OK] Template copiado para o build
)

:: ── Resultado ───────────────────────────────────────────────
echo.
echo ============================================================
echo  Build concluido!
echo  Pasta de saida: %OUTPUT_DIR%
echo.
echo  Para distribuir: compacte a pasta EcrysProject em um ZIP.
echo  O usuario final NAO precisa de Python instalado.
echo.
echo  IMPORTANTE:
echo  - O DOCX funciona sem Python e sem LibreOffice.
echo  - A previa em PDF e a exportacao PDF continuam dependendo de um
echo    conversor local, como LibreOffice.
echo ============================================================
echo.

explorer "%OUTPUT_DIR%"
pause
