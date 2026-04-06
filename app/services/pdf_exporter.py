from __future__ import annotations

import logging
import os
import shutil
import subprocess
from pathlib import Path

LOGGER = logging.getLogger("engelinc_documentos.pdf_exporter")


class PdfExporter:
    def available_backend(self) -> str | None:
        if self._disabled_by_build():
            return None

        libreoffice = self._find_libreoffice_binary()
        if libreoffice:
            return "LibreOffice"

        allow_word_backend = (
            os.environ.get("ENGELINC_ALLOW_WORD_PDF", os.environ.get("ECRYS_ALLOW_WORD_PDF", "0"))
            == "1"
        )
        if allow_word_backend:
            return "Word"

        return None

    def is_available(self) -> bool:
        return self.available_backend() is not None

    def unavailable_message(self) -> str:
        if self._disabled_by_build():
            return (
                "Esta build foi otimizada para gerar DOCX sem dependências externas. "
                "A exportação e a prévia em PDF ficam desativadas para manter o instalador mais leve."
            )
        return (
            "Conversão local para PDF indisponível. O aplicativo continua gerando DOCX, "
            "mas a prévia em PDF, a contagem real de páginas e a atualização automática "
            "do índice exigem LibreOffice ou Microsoft Word com suporte docx2pdf."
        )

    def export(self, docx_path: Path, output_pdf_path: Path) -> tuple[bool, str | None]:
        if self._disabled_by_build():
            return (
                False,
                self.unavailable_message(),
            )
        output_pdf_path.parent.mkdir(parents=True, exist_ok=True)

        libreoffice = self._find_libreoffice_binary()
        if libreoffice:
            cmd = [
                libreoffice,
                "--headless",
                "--convert-to",
                "pdf",
                str(docx_path),
                "--outdir",
                str(output_pdf_path.parent),
            ]
            try:
                subprocess.run(cmd, check=True, capture_output=True, text=True)
                generated = output_pdf_path.parent / f"{docx_path.stem}.pdf"
                if generated.exists() and generated != output_pdf_path:
                    generated.replace(output_pdf_path)
                if output_pdf_path.exists():
                    return True, None
            except BaseException as exc:  # pragma: no cover - environment-specific
                if isinstance(exc, KeyboardInterrupt):
                    raise
                LOGGER.info("LibreOffice PDF export unavailable: %s", exc)

        allow_word_backend = (
            os.environ.get("ENGELINC_ALLOW_WORD_PDF", os.environ.get("ECRYS_ALLOW_WORD_PDF", "0"))
            == "1"
        )
        if allow_word_backend:
            try:
                from docx2pdf import convert  # type: ignore

                convert(str(docx_path), str(output_pdf_path))
                if output_pdf_path.exists():
                    return True, None
            except BaseException as exc:  # pragma: no cover - environment-specific
                if isinstance(exc, KeyboardInterrupt):
                    raise
                LOGGER.info("docx2pdf export unavailable: %s", exc)

        return (
            False,
            self.unavailable_message(),
        )

    @staticmethod
    def _disabled_by_build() -> bool:
        return os.environ.get("ENGELINC_DISABLE_PDF_EXPORT", "0") == "1"

    def _find_libreoffice_binary(self) -> str | None:
        candidates = [
            shutil.which("libreoffice"),
            shutil.which("soffice"),
            # macOS
            "/Applications/LibreOffice.app/Contents/MacOS/soffice",
            str(Path.home() / "Applications" / "LibreOffice.app" / "Contents" / "MacOS" / "soffice"),
            "/Applications/OpenOffice.app/Contents/MacOS/soffice",
            "/usr/bin/soffice",
            "/usr/local/bin/soffice",
            "/opt/homebrew/bin/soffice",
            # Windows (common install paths)
            r"C:\Program Files\LibreOffice\program\soffice.exe",
            r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
            str(Path.home() / "AppData" / "Local" / "Programs" / "LibreOffice" / "program" / "soffice.exe"),
        ]
        for candidate in candidates:
            if candidate and Path(candidate).exists():
                return candidate
        return None
