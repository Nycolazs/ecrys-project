from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Signal


class PreviewWorker(QObject):
    """Background worker that generates a DOCX/PDF preview without blocking the UI."""

    finished = Signal(object, object)  # (GenerationResult, scroll_ratio: float | None)
    failed = Signal(str)

    def __init__(self, workflow, analysis, fields, request, scroll_ratio) -> None:
        super().__init__()
        self._workflow = workflow
        self._analysis = analysis
        self._fields = fields
        self._request = request
        self._scroll_ratio = scroll_ratio

    def run(self) -> None:
        try:
            result = self._workflow.generate(self._analysis, self._fields, self._request)
            self.finished.emit(result, self._scroll_ratio)
        except Exception as exc:
            self.failed.emit(str(exc))


class WeathersparkWorker(QObject):
    """Background worker that downloads a WeatherSpark temperature chart via Playwright."""

    finished = Signal(object)  # Path
    failed = Signal(str)

    def __init__(self, month: int, day: int, output_dir: Path) -> None:
        super().__init__()
        self._month = month
        self._day = day
        self._output_dir = output_dir

    def run(self) -> None:
        try:
            from app.services.weatherspark_chart import download_temperature_chart

            path = download_temperature_chart(self._month, self._day, self._output_dir)
            self.finished.emit(path)
        except Exception as exc:
            self.failed.emit(str(exc))
