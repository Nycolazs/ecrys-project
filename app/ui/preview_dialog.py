from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

try:
    from PySide6.QtPdf import QPdfDocument
    from PySide6.QtPdfWidgets import QPdfView
except Exception:  # pragma: no cover
    QPdfDocument = None  # type: ignore[assignment]
    QPdfView = None  # type: ignore[assignment]


class PreviewDialog(QDialog):
    def __init__(self, pdf_path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Pré-visualização do documento")
        self.resize(980, 760)

        if QPdfDocument is None or QPdfView is None:
            raise RuntimeError("Qt PDF não está disponível nesta instalação.")

        root = QVBoxLayout(self)

        top = QHBoxLayout()
        title = QLabel(f"Arquivo: {pdf_path.name}")
        title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        top.addWidget(title, 1)

        self._btn_zoom_out = QPushButton("-")
        self._btn_zoom_in = QPushButton("+")
        for btn in (self._btn_zoom_out, self._btn_zoom_in):
            btn.setFixedSize(28, 28)
            top.addWidget(btn)
        root.addLayout(top)

        self._document = QPdfDocument(self)
        self._view = QPdfView(self)
        self._view.setDocument(self._document)
        self._view.setPageMode(QPdfView.PageMode.MultiPage)
        self._view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        root.addWidget(self._view, 1)

        load_status = self._document.load(str(pdf_path))
        if load_status != QPdfDocument.Status.Ready:
            raise RuntimeError("Falha ao abrir PDF para pré-visualização.")

        self._btn_zoom_in.clicked.connect(self._zoom_in)
        self._btn_zoom_out.clicked.connect(self._zoom_out)

    def _zoom_in(self) -> None:
        self._view.setZoomMode(QPdfView.ZoomMode.Custom)
        self._view.setZoomFactor(self._view.zoomFactor() * 1.1)

    def _zoom_out(self) -> None:
        self._view.setZoomMode(QPdfView.ZoomMode.Custom)
        self._view.setZoomFactor(max(0.2, self._view.zoomFactor() / 1.1))
