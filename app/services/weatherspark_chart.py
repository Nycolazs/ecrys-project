from __future__ import annotations

import base64
import io
import logging
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

LOGGER = logging.getLogger("engelinc_documentos.weatherspark_chart")

LOCATION_ID = 31123

MONTH_NAMES = {
    1: "janeiro", 2: "fevereiro", 3: "março", 4: "abril",
    5: "maio", 6: "junho", 7: "julho", 8: "agosto",
    9: "setembro", 10: "outubro", 11: "novembro", 12: "dezembro",
}

MONTH_NAMES_URL = {
    1: "janeiro", 2: "fevereiro", 3: "mar%C3%A7o", 4: "abril",
    5: "maio", 6: "junho", 7: "julho", 8: "agosto",
    9: "setembro", 10: "outubro", 11: "novembro", 12: "dezembro",
}


def is_weatherspark_available() -> bool:
    if os.environ.get("ENGELINC_DISABLE_WEATHERSPARK", "0") == "1":
        return False

    try:
        from playwright.sync_api import sync_playwright as _sync_playwright  # noqa: F401
    except Exception:
        return False

    return any(_candidate.exists() for _candidate in _browser_candidates())


def _browser_candidates() -> tuple[Path, ...]:
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    env_browser_path = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "").strip()
    candidates = [
        bundle_root / "playwright_browsers",
        bundle_root / "playwright" / "driver" / "package" / ".local-browsers",
        bundle_root / "playwright" / "driver" / "package" / "ms-playwright",
        Path.home() / "AppData" / "Local" / "ms-playwright",
        Path.home() / "Library" / "Caches" / "ms-playwright",
        Path.home() / ".cache" / "ms-playwright",
    ]
    if env_browser_path:
        candidates.insert(0, Path(env_browser_path))
    return tuple(candidates)


def _build_url(month: int, day: int) -> str:
    return (
        f"https://pt.weatherspark.com/d/{LOCATION_ID}/{month}/{day}/"
        f"Condi%C3%A7%C3%B5es-meteorol%C3%B3gicas-caracter%C3%ADsticas-"
        f"de-Fortaleza-Cear%C3%A1-Brasil-em-{day}-de-{MONTH_NAMES_URL[month]}"
    )


def download_temperature_chart(month: int, day: int, output_dir: Path, *, large: bool = False) -> Path:
    """Baixa o gráfico de temperatura do WeatherSpark para Fortaleza-CE.

    Abre a página do dia informado via Playwright (headless), clica no botão
    de download do gráfico de temperatura, extrai o PNG codificado em base64
    do modal e salva em disco.

    Args:
        month: Mês (1-12).
        day: Dia (1-31).
        output_dir: Pasta onde o PNG será salvo.
        large: Se True, baixa a versão grande do PNG.

    Returns:
        Path do arquivo PNG salvo.
    """
    url = _build_url(month, day)
    LOGGER.info("Acessando WeatherSpark: %s", url)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(5000)

        # Hide the current-time indicator (red dot + white container) before download
        page.evaluate("""() => {
            const tempFig = document.querySelector('#Figures-Temperature');
            if (!tempFig) return;
            // Hide any small rect/g that acts as the current-time tooltip/container
            tempFig.querySelectorAll('rect, circle, g, use').forEach(function(el) {
                const fill = el.getAttribute('fill') || '';
                const cls = (el.getAttribute('class') || '').toLowerCase();
                // Red circles
                if (/^(red|#[ef][0-9a-f]{5}|rgb\\(2[0-9]{2},\\s*[0-3][0-9],\\s*[0-3][0-9]\\))$/i.test(fill)) {
                    el.style.visibility = 'hidden';
                    return;
                }
                // White tooltip boxes (small rects)
                if (el.tagName === 'rect') {
                    try {
                        const bbox = el.getBBox();
                        if (bbox.width < 40 && bbox.height < 40) {
                            const style = window.getComputedStyle(el);
                            const f = style.fill || fill;
                            if (f === 'rgb(255, 255, 255)' || f === '#ffffff' || f === 'white') {
                                el.style.visibility = 'hidden';
                            }
                        }
                    } catch(e) {}
                }
                // Classes hinting at current/now/dot
                if (cls.includes('current') || cls.includes('now') || cls.includes('dot') || cls.includes('today')) {
                    el.style.visibility = 'hidden';
                }
            });
        }""")
        page.wait_for_timeout(500)

        dl_link = page.query_selector('a.Download-link[data-target*="Figures-Temperature"]')
        if not dl_link:
            browser.close()
            raise RuntimeError("Botão de download de temperatura não encontrado na página.")

        dl_link.click()
        page.wait_for_timeout(2000)

        png_id = "Download-downloadLargePng" if large else "Download-downloadPng"
        png_el = page.query_selector(f"#{png_id}")
        if not png_el:
            browser.close()
            raise RuntimeError(f"Elemento #{png_id} não encontrado no modal de download.")

        href = png_el.get_attribute("href")
        browser.close()

    if not href or not href.startswith("data:image/png;base64,"):
        raise RuntimeError("Data URI do PNG não encontrada ou inválida.")

    png_bytes = base64.b64decode(href.split(",", 1)[1])
    png_bytes = _remove_red_dot(png_bytes)

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    suffix = "_grande" if large else ""
    filename = f"temperatura_fortaleza_{day:02d}_{MONTH_NAMES[month]}{suffix}.png"
    filepath = output_dir / filename

    filepath.write_bytes(png_bytes)
    LOGGER.info("Gráfico salvo: %s (%d bytes)", filepath, len(png_bytes))
    return filepath


def _remove_red_dot(png_bytes: bytes) -> bytes:
    """Remove o indicador de hora atual (bolinha vermelha + caixa branca) do gráfico."""
    try:
        from PIL import Image
        import numpy as np

        img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
        data = np.array(img, dtype=np.int32)

        r, g, b = data[:, :, 0], data[:, :, 1], data[:, :, 2]
        red_mask = (r > 180) & (g < 80) & (b < 80)

        if not red_mask.any():
            return png_bytes

        rows = np.where(red_mask.any(axis=1))[0]
        cols = np.where(red_mask.any(axis=0))[0]
        top, bottom = int(rows.min()), int(rows.max())
        left, right = int(cols.min()), int(cols.max())

        # Expand generously to cover the white tooltip box around the dot
        pad = 16
        top = max(0, top - pad)
        bottom = min(img.height - 1, bottom + pad)
        left = max(0, left - pad)
        right = min(img.width - 1, right + pad)

        h = img.height
        w = img.width

        # Reconstruct the patch by interpolating left/right neighbours column by column
        left_col = max(0, left - 1)
        right_col = min(w - 1, right + 1)
        for col in range(left, right + 1):
            t = (col - left) / max(1, right - left)
            data[top : bottom + 1, col] = (
                (1 - t) * data[top : bottom + 1, left_col].astype(float)
                + t * data[top : bottom + 1, right_col].astype(float)
            ).astype(np.int32)

        out = io.BytesIO()
        Image.fromarray(data.astype(np.uint8)).save(out, format="PNG")
        return out.getvalue()
    except Exception as exc:
        LOGGER.warning("Não foi possível remover a bolinha vermelha: %s", exc)
        return png_bytes
