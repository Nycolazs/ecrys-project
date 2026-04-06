from __future__ import annotations

import importlib
import logging
import re
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QObject, QSettings, QThread, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QCursor, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

try:
    from PySide6.QtPdf import QPdfDocument
    from PySide6.QtPdfWidgets import QPdfView
except Exception:  # pragma: no cover
    QPdfDocument = None  # type: ignore[assignment]
    QPdfView = None  # type: ignore[assignment]

from app.config import PROJECT_DISPLAY_NAME
import app.config.ui_fields as editable_fields_config
from app.models.entities import EditableField, GenerationRequest, TemplateAnalysisResult
from app.services.workflow import WorkflowService
from app.services.weatherspark_chart import is_weatherspark_available
from app.ui.field_editor import FieldEditorWidget
from app.ui.icons import app_icon, brand_pixmap
from app.ui.widgets import SpinnerWidget
from app.ui.workers import PreviewWorker, WeathersparkWorker


class MainWindow(QMainWindow):
    def __init__(self, project_root: Path) -> None:
        super().__init__()
        self.setWindowIcon(app_icon(project_root))
        self.setWindowTitle(f"{PROJECT_DISPLAY_NAME} - DOCX Studio")
        self.resize(1380, 900)

        self._project_root = project_root
        self._workflow = WorkflowService(project_root)
        self._pdf_export_available = self._workflow.pdf_export_available()
        self._pdf_backend_name = self._workflow.pdf_backend_name()
        self._pdf_unavailable_message = self._workflow.pdf_unavailable_message()
        self._weatherspark_available = is_weatherspark_available()
        self._analysis: TemplateAnalysisResult | None = None
        self._fields: tuple[EditableField, ...] = ()

        self._selected_logo_path: Path | None = None
        self._selected_chart_path: Path | None = None
        self._selected_croqui_path: Path | None = None
        self._restore_default_logo = False
        self._output_dir = project_root / "output"

        self._settings = QSettings("Engelinc", "Documentos")
        self._dark_mode = self._resolve_initial_theme()

        self._field_editor: FieldEditorWidget | None = None
        self._ws_thread: QThread | None = None
        self._ws_worker: WeathersparkWorker | None = None
        self._ws_jobs: dict[QObject, tuple[str, int, str]] = {}
        self._ws_threads_active: set[QThread] = set()
        self._live_preview_dir = self._output_dir / ".preview"
        self._live_preview_docx = self._live_preview_dir / "live_preview.docx"
        self._live_preview_pdf = self._live_preview_dir / "live_preview.pdf"
        self._preview_busy = False
        self._preview_pending = False
        self._last_preview_error: str | None = None
        self._preview_thread: QThread | None = None
        self._preview_worker: PreviewWorker | None = None

        self._build_ui()
        self._build_preview_timer()
        self._build_config_watcher()
        self._load_template()

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("appRoot")
        self.setCentralWidget(central)
        self.setStyleSheet(self._app_stylesheet())

        root = QVBoxLayout(central)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(14)

        hero_card = QFrame()
        hero_card.setProperty("surface", "hero")
        hero_layout = QVBoxLayout(hero_card)
        hero_layout.setContentsMargins(20, 18, 20, 18)
        hero_layout.setSpacing(14)

        hero_top_row = QHBoxLayout()
        hero_top_row.setSpacing(14)

        hero_logo_shell = QFrame()
        hero_logo_shell.setObjectName("heroLogoShell")
        hero_logo_layout = QVBoxLayout(hero_logo_shell)
        hero_logo_layout.setContentsMargins(10, 10, 10, 10)

        hero_logo = QLabel()
        hero_logo.setObjectName("heroLogo")
        hero_logo.setFixedSize(78, 78)
        hero_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo_pixmap = brand_pixmap(self._project_root)
        if not logo_pixmap.isNull():
            hero_logo.setPixmap(
                logo_pixmap.scaled(
                    62,
                    62,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        hero_logo_layout.addWidget(hero_logo)
        hero_top_row.addWidget(hero_logo_shell, 0, Qt.AlignmentFlag.AlignTop)

        hero_text = QVBoxLayout()
        hero_text.setSpacing(4)

        hero_kicker = QLabel("DOCX Studio")
        hero_kicker.setObjectName("heroKicker")

        hero_title = QLabel(PROJECT_DISPLAY_NAME)
        hero_title.setObjectName("heroTitle")

        hero_subtitle = QLabel(
            "Fluxo profissional para editar campos, trocar imagens e acompanhar a prévia do documento em tempo real."
        )
        hero_subtitle.setObjectName("heroSubtitle")
        hero_subtitle.setWordWrap(True)

        self.fields_chip = QLabel("0 campos")
        self.fields_chip.setProperty("role", "chip")
        self.fields_chip.setVisible(False)

        self.occurrences_chip = QLabel("0 ocorrências")
        self.occurrences_chip.setProperty("role", "chip")
        self.occurrences_chip.setVisible(False)

        hero_text.addWidget(hero_kicker)
        hero_text.addWidget(hero_title)
        hero_text.addWidget(hero_subtitle)
        hero_top_row.addLayout(hero_text, 1)

        self.config_chip = QLabel("Config ativa")
        self.config_chip.setProperty("role", "statusChip")
        self._set_widget_state(self.config_chip, "state", "ready")
        self.config_chip.setVisible(False)

        config_path = self._project_root / "app" / "config" / "ui_fields.py"
        self.config_path_label = QLabel(
            f"Configuração carregada de {config_path.relative_to(self._project_root)}"
        )
        self.config_path_label.setProperty("role", "muted")
        self.config_path_label.setWordWrap(True)
        self.config_path_label.setVisible(False)

        hero_layout.addLayout(hero_top_row)

        hero_bottom_row = QHBoxLayout()
        hero_bottom_row.setSpacing(12)

        output_card = QFrame()
        output_card.setProperty("surface", "heroSummary")
        output_layout = QHBoxLayout(output_card)
        output_layout.setContentsMargins(14, 12, 14, 12)
        output_layout.setSpacing(12)

        output_title = QLabel("Saída")
        output_title.setProperty("role", "eyebrow")

        self.output_label = QLabel(str(self._output_dir))
        self.output_label.setObjectName("cardValue")
        self.output_label.setWordWrap(True)

        output_text = QVBoxLayout()
        output_text.setSpacing(2)
        output_text.addWidget(output_title)
        output_text.addWidget(self.output_label)
        output_layout.addLayout(output_text, 1)

        self.chart_label = QLabel("Nenhum gráfico selecionado")
        self.chart_label.setObjectName("cardValue")
        self.chart_label.setWordWrap(True)
        self.chart_label.setVisible(False)

        btn_output = self._build_button("Escolher saída", "secondary")
        btn_generate_docx = self._build_button("Gerar DOCX", "secondary")
        btn_generate_pdf = self._build_button("Gerar DOCX + PDF", "primary")
        self._btn_generate_pdf = btn_generate_pdf

        btn_output.clicked.connect(self._choose_output_dir)
        btn_generate_docx.clicked.connect(lambda: self._generate(export_pdf=False))
        btn_generate_pdf.clicked.connect(lambda: self._generate(export_pdf=True))
        if self._pdf_export_available and self._pdf_backend_name:
            btn_generate_pdf.setToolTip(f"PDF gerado localmente via {self._pdf_backend_name}.")
        else:
            btn_generate_pdf.setVisible(False)

        self._dark_mode_btn = self._build_button(
            self._dark_mode_button_label(), "secondary"
        )
        self._dark_mode_btn.clicked.connect(self._toggle_dark_mode)

        actions_panel = QFrame()
        actions_panel.setProperty("surface", "heroActions")
        actions_row = QHBoxLayout(actions_panel)
        actions_row.setContentsMargins(10, 10, 10, 10)
        actions_row.setSpacing(8)
        actions_row.addWidget(btn_output)
        actions_row.addWidget(self._dark_mode_btn)
        actions_row.addWidget(btn_generate_docx)
        actions_row.addWidget(btn_generate_pdf)

        hero_bottom_row.addWidget(output_card, 1)
        hero_bottom_row.addWidget(actions_panel, 0, Qt.AlignmentFlag.AlignRight)
        hero_layout.addLayout(hero_bottom_row)
        root.addWidget(hero_card)

        self.template_label = QLabel("Carregando modelo...")
        self.detection_label = QLabel("Detecção de campos: pendente")
        self.template_label.setVisible(False)
        self.detection_label.setVisible(False)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(10)

        left_panel = QFrame()
        left_panel.setProperty("surface", "card")
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(20, 18, 20, 18)
        left_layout.setSpacing(12)

        left_header = QLabel("Campos editáveis")
        left_header.setObjectName("panelTitle")
        left_layout.addWidget(left_header)

        left_subtitle = QLabel(
            "Você pode criar textos, uploads, switches e listas repetíveis em "
            "app/config/ui_fields.py."
        )
        left_subtitle.setProperty("role", "muted")
        left_subtitle.setWordWrap(True)
        left_layout.addWidget(left_subtitle)

        self.fields_scroll = QScrollArea()
        self.fields_scroll.setObjectName("fieldScroll")
        self.fields_scroll.viewport().setObjectName("fieldScrollViewport")
        self.fields_scroll.setWidgetResizable(True)
        self.fields_scroll.setFrameShape(QFrame.Shape.NoFrame)
        left_layout.addWidget(self.fields_scroll, 1)

        right_panel = QFrame()
        right_panel.setProperty("surface", "card")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(20, 18, 20, 18)
        right_layout.setSpacing(12)

        preview_header_row = QHBoxLayout()
        preview_header_row.setSpacing(10)

        preview_title = QLabel("Pré-visualização ao vivo")
        preview_title.setObjectName("panelTitle")
        preview_header_row.addWidget(preview_title, 1)

        self._preview_spinner = SpinnerWidget(18, self)
        preview_header_row.addWidget(self._preview_spinner, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.preview_header_chip = QLabel("Aguardando")
        self.preview_header_chip.setProperty("role", "statusChip")
        self._set_widget_state(self.preview_header_chip, "state", "idle")
        preview_header_row.addWidget(self.preview_header_chip, 0, Qt.AlignmentFlag.AlignRight)
        right_layout.addLayout(preview_header_row)

        self.preview_status_label = QLabel("A prévia será gerada assim que o modelo terminar de carregar.")
        self.preview_status_label.setProperty("role", "muted")
        self.preview_status_label.setWordWrap(True)
        right_layout.addWidget(self.preview_status_label)

        preview_canvas = QFrame()
        preview_canvas.setProperty("surface", "subtle")
        preview_canvas_layout = QVBoxLayout(preview_canvas)
        preview_canvas_layout.setContentsMargins(10, 10, 10, 10)
        preview_canvas_layout.setSpacing(8)

        if QPdfDocument is not None and QPdfView is not None:
            self._pdf_document = QPdfDocument(self)
            self._pdf_view = QPdfView(self)
            self._pdf_view.setDocument(self._pdf_document)
            self._pdf_view.setPageMode(QPdfView.PageMode.MultiPage)
            self._pdf_view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
            preview_canvas_layout.addWidget(self._pdf_view, 1)

            self._preview_placeholder = QLabel(
                "Pré-visualização PDF indisponível no momento."
            )
            self._preview_placeholder.setWordWrap(True)
            self._preview_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._preview_placeholder.setVisible(False)
            preview_canvas_layout.addWidget(self._preview_placeholder, 1)
        else:
            self._pdf_document = None
            self._pdf_view = None
            self._preview_placeholder = QLabel("Prévia embutida indisponível porque o módulo QtPdf não está disponível.")
            self._preview_placeholder.setWordWrap(True)
            self._preview_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
            preview_canvas_layout.addWidget(self._preview_placeholder, 1)

        right_layout.addWidget(preview_canvas, 1)

        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setSizes([760, 620])

        root.addWidget(splitter, 1)

    def _build_preview_timer(self) -> None:
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(120)
        self._preview_timer.timeout.connect(self._update_live_preview)

    def _build_config_watcher(self) -> None:
        self._config_reload_timer = QTimer(self)
        self._config_reload_timer.setSingleShot(True)
        self._config_reload_timer.setInterval(250)
        self._config_reload_timer.timeout.connect(self._reload_editable_fields_config)

        self._config_watcher = QFileSystemWatcher(self)
        config_path = str(self._project_root / "app" / "config" / "ui_fields.py")
        self._config_watcher.addPath(config_path)
        self._config_watcher.fileChanged.connect(self._on_config_file_changed)
        self._set_config_feedback("Config ativa", "ready")

    def _append_log(self, text: str) -> None:
        logging.getLogger("engelinc_documentos.ui").info(text)

    def _load_template(self) -> None:
        try:
            template_ref, analysis, fields = self._workflow.load()
        except Exception as exc:
            self.template_label.setText(f"Erro no modelo: {exc}")
            self.detection_label.setText("Detecção de campos: falhou")
            self._set_preview_feedback(f"Falha ao carregar o modelo: {exc}", "error", "Erro")
            self._append_log(f"ERRO | Falha ao carregar modelo: {exc}")
            QMessageBox.critical(self, "Erro no modelo", str(exc))
            return

        self._analysis = analysis
        self._fields = fields
        self.template_label.setText(f"{template_ref.name} carregado a partir da raiz do projeto")
        self.detection_label.setText(
            f"{len(fields)} campos lógicos encontrados em {len(analysis.editable_occurrences)} ocorrências editáveis"
        )
        self._refresh_field_chips()

        self._field_editor = FieldEditorWidget(fields, weatherspark_enabled=self._weatherspark_available)
        self.fields_scroll.setWidget(self._field_editor)
        self._field_editor.fieldsChanged.connect(self._schedule_live_preview)
        self._field_editor.imagePickRequested.connect(self._on_image_pick_requested)
        self._field_editor.imageClearRequested.connect(self._on_image_clear_requested)
        self._field_editor.weathersparkChartRequested.connect(self._on_weatherspark_chart_requested)
        self._sync_image_captions()

        self._schedule_live_preview()
        self._append_log("INFO | Modelo carregado e campos extraídos de editado.docx")

    def _choose_output_dir(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self,
            "Escolher pasta de saída",
            str(self._output_dir),
        )
        if selected:
            self._output_dir = Path(selected)
            self._live_preview_dir = self._output_dir / ".preview"
            self._live_preview_docx = self._live_preview_dir / "live_preview.docx"
            self._live_preview_pdf = self._live_preview_dir / "live_preview.pdf"
            self.output_label.setText(str(self._output_dir))
            self._schedule_live_preview()

    def _choose_logo(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Escolher logo de substituição",
            str(self._project_root),
            "Images (*.png *.jpg *.jpeg)",
        )
        if file_path:
            self._selected_logo_path = Path(file_path)
            self._restore_default_logo = False
            self._sync_image_captions()
            self._schedule_live_preview()

    def _clear_logo(self) -> None:
        self._selected_logo_path = None
        self._restore_default_logo = False
        self._sync_image_captions()
        self._schedule_live_preview()

    def _restore_logo(self) -> None:
        self._selected_logo_path = None
        self._restore_default_logo = True
        self._sync_image_captions()
        self._schedule_live_preview()

    def _choose_chart(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Escolher gráfico climático",
            str(self._project_root),
            "Imagens (*.png *.jpg *.jpeg *.svg)",
        )
        if file_path:
            self._selected_chart_path = Path(file_path)
            self.chart_label.setText(self._selected_chart_path.name)
            self._sync_image_captions()
            self._schedule_live_preview()

    def _clear_chart(self) -> None:
        self._selected_chart_path = None
        self.chart_label.setText("Nenhum gráfico selecionado")
        self._sync_image_captions()
        self._schedule_live_preview()

    def _on_weatherspark_chart_requested(
        self,
        date_str: str,
        group_id: str,
        entry_index: int,
        image_field_id: str,
    ) -> None:
        if not date_str.strip():
            QMessageBox.warning(
                self,
                "Data não preenchida",
                "Preencha o campo 'Data da medição' antes de carregar o gráfico do Weatherspark.",
            )
            return

        day, month = self._parse_measurement_date(date_str)
        if day is None or month is None:
            QMessageBox.warning(
                self,
                "Data inválida",
                f"Não foi possível interpretar a data '{date_str}'.\n"
                "Use o formato: DD de Mês de AAAA (ex: 26 de Março de 2026).",
            )
            return

        self.chart_label.setText(f"Baixando gráfico do dia {day:02d}/{month:02d}…")
        if self._field_editor:
            self._field_editor.set_image_caption("chart", f"Baixando gráfico do dia {day:02d}/{month:02d}…")
            if group_id and image_field_id and entry_index >= 0:
                self._field_editor.set_repeatable_image_caption(
                    group_id,
                    entry_index,
                    image_field_id,
                    f"Baixando gráfico do dia {day:02d}/{month:02d}…",
                )

        output_dir = self._project_root / "output" / "weatherspark"
        worker = WeathersparkWorker(month, day, output_dir)
        thread = QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_weatherspark_done)
        worker.failed.connect(self._on_weatherspark_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(thread.deleteLater)
        self._ws_jobs[worker] = (group_id, entry_index, image_field_id)
        self._ws_threads_active.add(thread)
        thread.finished.connect(lambda t=thread: self._ws_threads_active.discard(t))
        self._ws_thread = thread
        self._ws_worker = worker
        thread.start()

    @staticmethod
    def _parse_measurement_date(date_str: str) -> tuple[int | None, int | None]:
        import re
        months_pt = {
            "janeiro": 1, "fevereiro": 2, "março": 3, "marco": 3,
            "abril": 4, "maio": 5, "junho": 6, "julho": 7,
            "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12,
        }
        numeric = re.search(r"\b(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{2,4})\b", date_str)
        if numeric:
            day = int(numeric.group(1))
            month = int(numeric.group(2))
            if 1 <= day <= 31 and 1 <= month <= 12:
                return day, month
        m = re.search(r"(\d{1,2})\s+de\s+(\w+)", date_str, re.IGNORECASE)
        if not m:
            return None, None
        day = int(m.group(1))
        month_name = m.group(2).lower()
        import unicodedata
        month_name = "".join(
            ch for ch in unicodedata.normalize("NFD", month_name)
            if not unicodedata.combining(ch)
        )
        month = months_pt.get(month_name)
        if month is None:
            return None, None
        return day, month

    def _on_weatherspark_done(self, path: object) -> None:
        sender = self.sender()
        context = self._ws_jobs.pop(sender, None) if sender is not None else None
        self._ws_thread = None
        self._ws_worker = None
        chart_path = Path(str(path))
        self._selected_chart_path = chart_path
        self.chart_label.setText(chart_path.name)
        if context is not None and self._field_editor is not None:
            group_id, entry_index, image_field_id = context
            if group_id and image_field_id and entry_index >= 0:
                self._field_editor.set_repeatable_image_path(group_id, entry_index, image_field_id, chart_path)
        self._sync_image_captions()
        self._schedule_live_preview()

    def _on_weatherspark_failed(self, error: str) -> None:
        sender = self.sender()
        self._ws_jobs.pop(sender, None) if sender is not None else None
        self._ws_thread = None
        self._ws_worker = None
        if self._selected_chart_path is None:
            self.chart_label.setText("Nenhum gráfico selecionado")
            if self._field_editor:
                self._field_editor.set_image_caption("chart", "Nenhum gráfico selecionado (área ficará em branco)")
        QMessageBox.critical(
            self,
            "Erro ao baixar gráfico",
            f"Não foi possível baixar o gráfico do Weatherspark:\n\n{error}",
        )

    def closeEvent(self, event: QCloseEvent) -> None:  # type: ignore[override]
        for thread in list(self._ws_threads_active):
            if thread.isRunning():
                thread.quit()
                thread.wait(3000)
        self._ws_threads_active.clear()
        super().closeEvent(event)

    def _choose_croqui(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Escolher imagem do croqui",
            str(self._project_root),
            "Imagens (*.png *.jpg *.jpeg *.svg)",
        )
        if file_path:
            self._selected_croqui_path = Path(file_path)
            self._sync_image_captions()
            self._schedule_live_preview()

    def _clear_croqui(self) -> None:
        self._selected_croqui_path = None
        self._sync_image_captions()
        self._schedule_live_preview()

    def _generate(self, export_pdf: bool) -> None:
        if not self._analysis or not self._field_editor:
            QMessageBox.warning(self, "Indisponível", "Os dados do modelo ainda não foram carregados.")
            return

        if export_pdf and not self._pdf_export_available:
            QMessageBox.information(
                self,
                "PDF indisponível",
                self._pdf_unavailable_message() + "\n\nO DOCX será gerado normalmente.",
            )
            export_pdf = False

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_docx = self._output_dir / f"engelinc_documentos_{timestamp}.docx"

        request = self._build_request(output_docx=output_docx, export_pdf=export_pdf)

        try:
            result = self._workflow.generate(self._analysis, self._fields, request)
        except BaseException as exc:
            if isinstance(exc, KeyboardInterrupt):
                raise
            self._append_log(f"ERRO | Falha na geração: {exc}")
            QMessageBox.critical(self, "Falha na geração", str(exc))
            return

        message = (
            f"DOCX gerado:\n{result.docx_path}\n\n"
            f"Campos substituídos: {result.replaced_fields}\n"
            f"Ocorrências substituídas: {result.replaced_occurrences}\n"
            f"Logo esquerda atualizada: {'Sim' if result.logo_replaced else 'Não'}"
        )
        if result.pdf_path:
            message += f"\nPDF gerado:\n{result.pdf_path}"
        if result.warnings:
            message += "\n\nAvisos:\n" + "\n".join(result.warnings)

        self._append_log(f"INFO | Geração concluída: {result.docx_path}")
        QMessageBox.information(self, "Concluído", message)

    def _schedule_live_preview(self) -> None:
        if not self._can_render_live_preview():
            self._preview_timer.stop()
            self._preview_spinner.stop()
            self._show_preview_unavailable_state()
            return
        self._preview_spinner.start()
        self._set_preview_feedback("Gerando uma nova prévia com as alterações atuais...", "loading", "Atualizando")
        self._preview_timer.start()

    def _update_live_preview(self) -> None:
        if not self._analysis or not self._field_editor:
            return
        if not self._can_render_live_preview():
            self._preview_spinner.stop()
            self._show_preview_unavailable_state()
            return

        if self._preview_busy:
            self._preview_pending = True
            return

        self._preview_busy = True
        self._last_preview_error = None

        scroll_state = None
        if self._pdf_view is not None:
            bar = self._pdf_view.verticalScrollBar()
            max_value = max(1, bar.maximum())
            scroll_state = {
                "ratio": bar.value() / max_value,
                "value": bar.value(),
                "max": bar.maximum(),
            }

        self._live_preview_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self._live_preview_docx = self._live_preview_dir / f"live_preview_{stamp}.docx"
        self._live_preview_pdf = self._live_preview_dir / f"live_preview_{stamp}.pdf"

        request = self._build_request(output_docx=self._live_preview_docx, export_pdf=True)

        worker = PreviewWorker(self._workflow, self._analysis, self._fields, request, scroll_state)
        thread = QThread(self)
        worker.moveToThread(thread)

        thread.started.connect(worker.run)
        worker.finished.connect(self._on_preview_done)
        worker.failed.connect(self._on_preview_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_preview_thread_done)

        self._preview_worker = worker
        self._preview_thread = thread
        thread.start()

    def _can_render_live_preview(self) -> bool:
        return self._pdf_document is not None and self._pdf_view is not None and self._pdf_export_available

    def _show_preview_unavailable_state(self) -> None:
        if self._pdf_document is None or self._pdf_view is None:
            message = "Prévia embutida indisponível porque o módulo QtPdf não está disponível nesta build."
        else:
            message = self._pdf_unavailable_message()
        if self._pdf_view is not None:
            self._pdf_view.setVisible(False)
        if hasattr(self, "_preview_placeholder") and self._preview_placeholder is not None:
            self._preview_placeholder.setText(message)
            self._preview_placeholder.setVisible(True)
        self._set_preview_feedback(message, "warning", "Prévia indisponível")

    def _on_preview_done(self, result: object, scroll_state: object) -> None:
        from app.models.entities import GenerationResult
        assert isinstance(result, GenerationResult)

        self._preview_spinner.stop()
        if result.pdf_path and result.pdf_path.exists() and self._pdf_document is not None:
            self._pdf_document.load(str(result.pdf_path))
            if self._pdf_view is not None:
                self._pdf_view.setVisible(True)
            if hasattr(self, "_preview_placeholder") and self._preview_placeholder is not None:
                self._preview_placeholder.setVisible(False)
            self._set_preview_feedback(
                f"Prévia atualizada às {datetime.now().strftime('%H:%M:%S')}.",
                "ready",
                "Prévia pronta",
            )
            if isinstance(scroll_state, dict) and self._pdf_view is not None:
                QTimer.singleShot(40, lambda: self._restore_preview_scroll_with_retry(scroll_state, attempts=8))
        else:
            unique_warnings = list(dict.fromkeys(w for w in result.warnings if w))
            warning_text = (
                " ".join(unique_warnings)
                if unique_warnings
                else "Prévia em PDF indisponível no painel direito."
            )
            if self._pdf_view is not None:
                self._pdf_view.setVisible(False)
            if hasattr(self, "_preview_placeholder") and self._preview_placeholder is not None:
                self._preview_placeholder.setText(warning_text)
                self._preview_placeholder.setVisible(True)
            self._set_preview_feedback(warning_text, "warning", "Prévia parcial")
            self._last_preview_error = warning_text

    def _on_preview_failed(self, error: str) -> None:
        self._preview_spinner.stop()
        self._last_preview_error = error
        if self._pdf_view is not None:
            self._pdf_view.setVisible(False)
        if hasattr(self, "_preview_placeholder") and self._preview_placeholder is not None:
            self._preview_placeholder.setText(f"Falha ao gerar pré-visualização: {error}")
            self._preview_placeholder.setVisible(True)
        self._set_preview_feedback(f"Falha na prévia: {error}", "error", "Falha")

    def _on_preview_thread_done(self) -> None:
        self._preview_busy = False
        self._preview_worker = None
        self._preview_thread = None
        if self._preview_pending:
            self._preview_pending = False
            self._schedule_live_preview()

    def _restore_preview_scroll(self, scroll_ratio: float) -> None:
        if self._pdf_view is None:
            return
        bar = self._pdf_view.verticalScrollBar()
        target = int(max(0.0, min(1.0, scroll_ratio)) * max(1, bar.maximum()))
        bar.setValue(target)

    def _restore_preview_scroll_with_retry(self, scroll_state: dict, attempts: int = 6) -> None:
        if self._pdf_view is None:
            return

        bar = self._pdf_view.verticalScrollBar()
        current_max = bar.maximum()

        ratio = float(scroll_state.get("ratio", 0.0))
        ratio = max(0.0, min(1.0, ratio))
        target = int(ratio * max(1, current_max))

        if target > 0 and current_max <= 1 and attempts > 0:
            QTimer.singleShot(80, lambda: self._restore_preview_scroll_with_retry(scroll_state, attempts - 1))
            return

        bar.setValue(target)

        if attempts > 0 and abs(bar.value() - target) > 3:
            QTimer.singleShot(60, lambda: self._restore_preview_scroll_with_retry(scroll_state, attempts - 1))

    def _find_field_for_target(self, target: dict) -> EditableField | None:
        from app.config.ui_fields import normalized, target_values
        kind = str(target.get("kind", ""))
        values = target_values(target)
        for field in self._fields:
            if kind == "value_contains":
                field_n = normalized(field.value)
                if any(normalized(v) in field_n for v in values):
                    return field
            elif kind == "value_exact":
                field_n = normalized(field.value)
                if field_n in {normalized(v) for v in values}:
                    return field
            elif kind == "label":
                if any(normalized(field.label) == normalized(v) for v in values):
                    return field
        return None

    def _find_occurrence_for_target(
        self,
        target: dict,
        *,
        occurrence_index: int = 0,
    ) -> tuple[EditableField, str] | None:
        from app.config.ui_fields import normalized, target_values
        from app.models.entities import ParagraphLocation

        def location_sort_key(location: ParagraphLocation) -> tuple:
            story_rank = {"document": 0, "header": 1, "footer": 2}.get(str(location.story), 9)
            return (
                story_rank,
                int(location.section_index),
                tuple(int(v) for v in location.table_path),
                int(location.row_index) if location.row_index is not None else -1,
                int(location.col_index) if location.col_index is not None else -1,
                int(location.paragraph_index),
            )

        kind = str(target.get("kind", ""))
        values = target_values(target)
        if not values:
            return None

        candidates: list[tuple[EditableField, str, ParagraphLocation]] = []
        for field in self._fields:
            if kind == "label":
                if not any(normalized(field.label) == normalized(v) for v in values):
                    continue
                for occ in field.occurrences:
                    candidates.append((field, occ.occurrence_id, occ.location))
                continue

            for occ in field.occurrences:
                occ_n = normalized(occ.text)
                if kind == "value_contains":
                    matched = any(normalized(v) in occ_n for v in values)
                elif kind == "value_exact":
                    matched = occ_n in {normalized(v) for v in values}
                else:
                    matched = False
                if matched:
                    candidates.append((field, occ.occurrence_id, occ.location))

        if not candidates:
            return None

        candidates.sort(key=lambda item: location_sort_key(item[2]))
        idx = max(occurrence_index, 0)
        if idx >= len(candidates):
            return None
        field, occ_id, _location = candidates[idx]
        return field, occ_id

    def _target_usage_key(self, target: dict) -> str:
        kind = str(target.get("kind", ""))
        values = tuple(str(v).strip() for v in target.get("values", []))
        return f"{kind}|{'|'.join(values)}"

    def _build_request(self, output_docx: Path, export_pdf: bool) -> GenerationRequest:
        assert self._analysis is not None
        assert self._field_editor is not None

        field_values = self._field_editor.field_values()
        occurrence_values: dict[str, str] = {}
        force_plain_field_ids: set[str] = set()
        bold_prefix_by_field_id: dict[str, str] = {}
        plain_input_prefix_by_field_id: dict[str, str] = {}
        target_usage_counts: dict[str, int] = {}

        # Resolve repeatable group per-entry values to document field IDs
        entry_values = self._field_editor.repeatable_entry_values()
        measurement_count = max(1, len(entry_values.get("measurement_entries", [])))
        replacement_chart_paths: list[Path | None] = []
        measurement_entry_final_values: list[dict[str, str]] = []
        photo_records: list[dict[str, str]] = []
        for entry in entry_values.get("measurement_entries", []):
            chart_raw = str(entry.get("support_image", "")).strip()
            if not chart_raw:
                replacement_chart_paths.append(None)
                continue
            chart_path = Path(chart_raw)
            if chart_path.exists():
                replacement_chart_paths.append(chart_path)
            else:
                replacement_chart_paths.append(None)

        for entry in entry_values.get("photo_records_gallery", []):
            photo_records.append(
                {
                    "photo_path": str(entry.get("photo", "")).strip(),
                    "description": str(entry.get("description", "")).strip(),
                }
            )

        for group_id, entries in entry_values.items():
            group_item = next(
                (item for item in editable_fields_config.EDITABLE_ITEMS if str(item.get("item_id", "")) == group_id),
                None,
            )
            if group_item is None:
                continue
            for entry_idx, entry_field_vals in enumerate(entries):
                # Collect per-entry final values for measurement blocks
                is_measurement = group_id == "measurement_entries"
                entry_final_vals: dict[str, str] = {}
                for field_spec in group_item.get("fields", []):
                    f_id = str(field_spec.get("field_id", "")).strip()
                    per_entry_targets = field_spec.get("per_entry_targets", [])
                    if not f_id or not per_entry_targets:
                        continue
                    value = entry_field_vals.get(f_id, "").strip()

                    # Normalizar data da medição para dd/mm/yyyy
                    if f_id == "measurement_date" and value:
                        value = self._format_date_ddmmyyyy(value) or value

                    static_prefix = str(field_spec.get("value_prefix", ""))
                    prefix = static_prefix
                    dynamic_prefix = ""
                    prefix_pattern = str(field_spec.get("value_prefix_pattern", ""))
                    if prefix_pattern:
                        dynamic_prefix = prefix_pattern.format(n=entry_idx + 1)
                        prefix = prefix + dynamic_prefix
                    suffix = str(field_spec.get("value_suffix", ""))
                    suffix_pattern = str(field_spec.get("value_suffix_pattern", ""))
                    if suffix_pattern:
                        suffix = suffix + suffix_pattern.format(n=entry_idx + 1)
                    fallback = str(field_spec.get("preview_fallback", ""))
                    allow_empty_override = False
                    if f_id == "title" and not value:
                        # Por padrão, nome da medição vazio até o usuário preencher.
                        final_value = ""
                        allow_empty_override = True
                    elif value:
                        final_value = prefix + value + suffix
                    elif prefix:
                        final_value = prefix
                    else:
                        final_value = fallback

                    if is_measurement:
                        entry_final_vals[f_id] = final_value

                    # O template base contém apenas M01 e M02.
                    # Entradas de medição 3+ devem alimentar somente a clonagem
                    # posterior (measurement_entry_final_values), sem tentar
                    # mapear/reescrever ocorrências do template original.
                    if is_measurement and entry_idx >= 2:
                        continue

                    target_idx = min(entry_idx, len(per_entry_targets) - 1)
                    target = per_entry_targets[target_idx]
                    usage_key = self._target_usage_key(target)
                    usage_idx = target_usage_counts.get(usage_key, 0)
                    matched_occ = self._find_occurrence_for_target(target, occurrence_index=usage_idx)
                    matched = matched_occ[0] if matched_occ is not None else None
                    matched_occ_id = matched_occ[1] if matched_occ is not None else None
                    if matched is not None:
                        target_usage_counts[usage_key] = usage_idx + 1
                        if bool(field_spec.get("plain_input_only", False)) and (prefix or suffix):
                            bold_prefix_by_field_id[matched.field_id] = static_prefix
                            plain_input_prefix_by_field_id[matched.field_id] = dynamic_prefix
                        if bool(field_spec.get("force_plain", False)):
                            force_plain_field_ids.add(matched.field_id)
                        existing = field_values.get(matched.field_id)
                        # Don't overwrite a non-empty value with an empty one
                        if final_value or not existing or allow_empty_override:
                            field_values[matched.field_id] = final_value
                        if matched_occ_id and (final_value or allow_empty_override):
                            occurrence_values[matched_occ_id] = final_value
                if is_measurement:
                    measurement_entry_final_values.append(entry_final_vals)
        return GenerationRequest(
            template_path=self._analysis.template_path,
            output_docx_path=output_docx,
            field_values=field_values,
            linked_groups=self._field_editor.linked_groups(),
            occurrence_values=occurrence_values,
            switch_values=self._field_editor.switch_values(),
            replacement_logo_path=self._selected_logo_path,
            replacement_chart_path=self._selected_chart_path,
            replacement_chart_paths=replacement_chart_paths,
            replacement_croqui_path=self._selected_croqui_path,
            restore_default_logo=self._restore_default_logo,
            export_pdf=export_pdf,
            measurement_count=measurement_count,
            measurement_entry_final_values=measurement_entry_final_values,
            photo_records=photo_records,
            force_plain_field_ids=force_plain_field_ids,
            bold_prefix_by_field_id=bold_prefix_by_field_id,
            plain_input_prefix_by_field_id=plain_input_prefix_by_field_id,
        )

    def _sync_image_captions(self) -> None:
        if self._field_editor is None:
            return

        if self._restore_default_logo:
            self._field_editor.set_image_caption("logo", "Logo: restaurar original do template")
        elif self._selected_logo_path is None:
            self._field_editor.set_image_caption("logo", "Logo: nenhuma selecionada (área ficará em branco)")
        else:
            self._field_editor.set_image_caption("logo", f"Logo: {self._selected_logo_path.name}")

        if self._selected_chart_path is None:
            self._field_editor.set_image_caption("chart", "Nenhum gráfico selecionado (área ficará em branco)")
        else:
            self._field_editor.set_image_caption("chart", f"Gráfico: {self._selected_chart_path.name}")

        if self._selected_croqui_path is None:
            self._field_editor.set_image_caption("croqui", "Croqui: nenhuma imagem selecionada (área ficará em branco)")
        else:
            self._field_editor.set_image_caption("croqui", f"Croqui: {self._selected_croqui_path.name}")

    @staticmethod
    def _format_date_ddmmyyyy(raw: str) -> str | None:
        text = (raw or "").strip()
        if not text:
            return None

        numeric = re.search(r"\b(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{2,4})\b", text)
        if numeric:
            day = int(numeric.group(1))
            month = int(numeric.group(2))
            year = int(numeric.group(3))
            if year < 100:
                year += 2000
            return f"{day:02d}/{month:02d}/{year:04d}"

        written = re.search(r"(\d{1,2})\s+de\s+([A-Za-zÀ-ÿ]+)\s+de\s+(\d{4})", text, flags=re.IGNORECASE)
        if not written:
            return None

        import unicodedata

        months_pt = {
            "janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4,
            "maio": 5, "junho": 6, "julho": 7, "agosto": 8,
            "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12,
        }
        day = int(written.group(1))
        month_name = written.group(2).lower()
        month_name = "".join(
            ch for ch in unicodedata.normalize("NFD", month_name)
            if not unicodedata.combining(ch)
        )
        month = months_pt.get(month_name)
        if month is None:
            return None
        year = int(written.group(3))
        return f"{day:02d}/{month:02d}/{year:04d}"

    @staticmethod
    def _format_qdate_to_portuguese(date_str: str) -> str | None:
        """Converte data do QDate (dd/mm/yyyy) para português (dd de Mês de yyyy)."""
        text = (date_str or "").strip()
        if not text:
            return None
        
        import unicodedata
        
        # Esperar formato dd/mm/yyyy do QDateEdit
        match = re.search(r"\b(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{4})\b", text)
        if not match:
            return None
        
        day = int(match.group(1))
        month = int(match.group(2))
        year = int(match.group(3))
        
        months_pt = [
            "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
            "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"
        ]
        
        if month < 1 or month > 12:
            return None
        
        month_name = months_pt[month - 1]
        return f"{day} de {month_name} de {year}"

    def _on_image_pick_requested(self, action: str) -> None:
        if action == "logo":
            self._choose_logo()
        elif action == "chart":
            self._choose_chart()
        elif action == "croqui":
            self._choose_croqui()

    def _on_image_clear_requested(self, action: str) -> None:
        if action == "logo":
            self._clear_logo()
        elif action == "chart":
            self._clear_chart()
        elif action == "croqui":
            self._clear_croqui()

    def _on_config_file_changed(self, path: str) -> None:
        _ = path
        self._config_reload_timer.start()

    def _reload_editable_fields_config(self) -> None:
        try:
            importlib.invalidate_caches()
            importlib.reload(editable_fields_config)
        except Exception as exc:
            self._set_config_feedback("Config inválida", "error")
            self._set_preview_feedback(f"Erro no arquivo de configuração: {exc}", "error", "Config inválida")
            self._append_log(f"ERRO | Configuração inválida em app/config/ui_fields.py: {exc}")
            return

        config_path = str(self._project_root / "app" / "config" / "ui_fields.py")
        watched = set(self._config_watcher.files())
        if config_path not in watched:
            self._config_watcher.addPath(config_path)

        if self._analysis is not None:
            self._field_editor = FieldEditorWidget(
                self._fields,
                weatherspark_enabled=self._weatherspark_available,
            )
            self.fields_scroll.setWidget(self._field_editor)
            self._field_editor.fieldsChanged.connect(self._schedule_live_preview)
            self._field_editor.imagePickRequested.connect(self._on_image_pick_requested)
            self._field_editor.imageClearRequested.connect(self._on_image_clear_requested)
            self._field_editor.weathersparkChartRequested.connect(self._on_weatherspark_chart_requested)
            self._sync_image_captions()
            self._schedule_live_preview()
            self._append_log("INFO | Configuração de campos recarregada automaticamente")

        self._set_config_feedback("Config recarregada", "ready")

    def _refresh_field_chips(self) -> None:
        field_count = len(self._fields)
        occurrence_count = len(self._analysis.editable_occurrences) if self._analysis else 0
        self.fields_chip.setText(f"{field_count} campo{'s' if field_count != 1 else ''}")
        self.occurrences_chip.setText(
            f"{occurrence_count} ocorrência{'s' if occurrence_count != 1 else ''}"
        )

    def _set_config_feedback(self, chip_text: str, state: str) -> None:
        self.config_chip.setText(chip_text)
        self._set_widget_state(self.config_chip, "state", state)

    def _set_preview_feedback(self, detail: str, state: str, chip_text: str) -> None:
        self.preview_status_label.setText(detail)
        self.preview_header_chip.setText(chip_text)
        self._set_widget_state(self.preview_header_chip, "state", state)

    def _set_widget_state(self, widget: QWidget, name: str, value: str) -> None:
        widget.setProperty(name, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()

    def _build_button(self, text: str, kind: str) -> QPushButton:
        button = QPushButton(text)
        button.setProperty("kind", kind)
        button.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        button.setMinimumHeight(40)
        return button

    # ── Dark mode ─────────────────────────────────────────────────────────

    @staticmethod
    def _system_is_dark() -> bool:
        """Detect whether the OS is using a dark colour scheme."""
        app = QApplication.instance()
        if app is not None:
            palette = app.palette()
            bg = palette.color(QPalette.ColorRole.Window)
            return bg.lightnessF() < 0.5
        return False

    def _resolve_initial_theme(self) -> bool:
        """Return True if dark mode should be active on startup."""
        saved = self._settings.value("dark_mode", None)
        if saved is not None:
            return str(saved).lower() in ("true", "1")
        return self._system_is_dark()

    def _dark_mode_button_label(self) -> str:
        return "Modo claro" if self._dark_mode else "Modo escuro"

    def _toggle_dark_mode(self) -> None:
        self._dark_mode = not self._dark_mode
        self._settings.setValue("dark_mode", self._dark_mode)
        self.setStyleSheet(self._app_stylesheet())
        self._dark_mode_btn.setText(self._dark_mode_button_label())

    def _app_stylesheet(self) -> str:
        if self._dark_mode:
            return self._dark_stylesheet()
        return self._light_stylesheet()

    @staticmethod
    def _light_stylesheet() -> str:
        return """
        QWidget#appRoot {
            background: #f4f7fb;
            color: #152232;
            font-size: 13px;
        }
        QFrame[surface="hero"] {
            background: qlineargradient(
                x1: 0, y1: 0, x2: 1, y2: 1,
                stop: 0 #f8fbff,
                stop: 0.42 #eef5fd,
                stop: 1 #e0eaf5
            );
            border: 1px solid #ccd9e6;
            border-radius: 26px;
        }
        QFrame#heroLogoShell {
            background: #ffffff;
            border: 1px solid #d5e1ec;
            border-radius: 28px;
        }
        QFrame[surface="heroSummary"] {
            background: rgba(255, 255, 255, 0.76);
            border: 1px solid #d2ddea;
            border-radius: 20px;
        }
        QFrame[surface="heroActions"] {
            background: rgba(248, 251, 255, 0.74);
            border: 1px solid #d0dbe8;
            border-radius: 20px;
        }
        QFrame[surface="heroUtility"] {
            background: rgba(246, 250, 255, 0.88);
            border: 1px solid #d3deea;
            border-radius: 18px;
        }
        QFrame[surface="card"] {
            background: #ffffff;
            border: 1px solid #d8e2ed;
            border-radius: 22px;
        }
        QFrame[surface="subtle"] {
            background: #f7fafc;
            border: 1px solid #dbe6f0;
            border-radius: 18px;
        }
        QFrame[surface="section"] {
            background: #ffffff;
            border: 1px solid #dbe5ef;
            border-radius: 20px;
        }
        QFrame[surface="fieldCard"] {
            background: #f9fbfd;
            border: 1px solid #dbe5ef;
            border-radius: 16px;
        }
        QFrame[surface="info"] {
            background: #edf6ff;
            border: 1px solid #cfe0f3;
            border-radius: 18px;
        }
        QLabel#heroTitle {
            background: transparent;
            color: #0f2339;
            font-size: 28px;
            font-weight: 800;
        }
        QLabel#heroKicker {
            background: transparent;
            color: #5c7897;
            font-size: 11px;
            font-weight: 800;
        }
        QLabel#heroSubtitle {
            background: transparent;
            color: #5f7287;
            font-size: 13px;
        }
        QLabel#heroLogo {
            background: transparent;
            border: none;
        }
        QLabel#sectionTitle {
            background: transparent;
            color: #14304d;
            font-size: 18px;
            font-weight: 700;
        }
        QLabel#fieldTitle {
            background: transparent;
            color: #173152;
            font-size: 15px;
            font-weight: 700;
        }
        QLabel#cardTitle {
            background: transparent;
            color: #1a3452;
            font-size: 16px;
            font-weight: 800;
        }
        QLabel#panelTitle {
            background: transparent;
            color: #163552;
            font-size: 21px;
            font-weight: 700;
        }
        QLabel#cardValue {
            background: transparent;
            color: #10253c;
            font-size: 13px;
            font-weight: 600;
        }
        QLabel[role="eyebrow"] {
            background: transparent;
            color: #5d7693;
            font-size: 11px;
            font-weight: 700;
        }
        QLabel[role="muted"] {
            background: transparent;
            color: #66778a;
        }
        QLabel[role="chip"] {
            background: rgba(255, 255, 255, 0.82);
            border: 1px solid #d4dfeb;
            border-radius: 13px;
            color: #26405c;
            font-weight: 700;
            padding: 6px 11px;
        }
        QLabel[role="statusChip"] {
            border-radius: 12px;
            font-weight: 700;
            padding: 6px 10px;
        }
        QLabel[role="statusChip"][state="idle"] {
            background: #f3f6f9;
            border: 1px solid #d7dee7;
            color: #5d6878;
        }
        QLabel[role="statusChip"][state="loading"] {
            background: #fff4dc;
            border: 1px solid #f1d28a;
            color: #8a5b00;
        }
        QLabel[role="statusChip"][state="ready"] {
            background: #e8f7ed;
            border: 1px solid #bcdcc8;
            color: #1f6a38;
        }
        QLabel[role="statusChip"][state="warning"] {
            background: #fff3e7;
            border: 1px solid #f0c8a0;
            color: #9a4e10;
        }
        QLabel[role="statusChip"][state="error"] {
            background: #fdecec;
            border: 1px solid #efc3c3;
            color: #a12c2c;
        }
        QPushButton {
            background: #ffffff;
            border: 1px solid #c9d6e3;
            border-radius: 14px;
            color: #14304d;
            font-size: 12px;
            font-weight: 700;
            padding: 9px 16px;
        }
        QPushButton:hover {
            background: #f3f7fb;
        }
        QPushButton:pressed {
            background: #eaf0f6;
        }
        QPushButton[kind="primary"] {
            background: #13355b;
            border: 1px solid #13355b;
            color: #ffffff;
        }
        QPushButton[kind="primary"]:hover {
            background: #102d4d;
        }
        QPushButton[kind="secondary"] {
            background: #eef4fb;
            border: 1px solid #c9d7e8;
            color: #153250;
        }
        QPushButton[kind="secondary"]:hover {
            background: #e3edf8;
        }
        QPushButton[kind="ghost"] {
            background: #ffffff;
            border: 1px dashed #cad6e2;
            color: #6e7785;
        }
        QPushButton[kind="ghost"]:hover {
            background: #f6f9fc;
        }
        QLineEdit, QTextEdit {
            background: #ffffff;
            border: 1px solid #cfd9e5;
            border-radius: 14px;
            color: #152232;
            padding: 10px 12px;
            selection-background-color: #2f6fb0;
            selection-color: #ffffff;
        }
        QLineEdit:focus, QTextEdit:focus {
            background: #fcfeff;
            border: 1px solid #2f6fb0;
        }
        QDateEdit {
            background: #ffffff;
            border: 1px solid #cfd9e5;
            border-radius: 14px;
            color: #152232;
            padding: 5px 12px;
            selection-background-color: #2f6fb0;
            selection-color: #ffffff;
        }
        QDateEdit:focus {
            background: #fcfeff;
            border: 1px solid #2f6fb0;
        }
        QDateEdit::drop-down {
            border: none;
            background: transparent;
            width: 0px;
        }
        QDateEdit::down-arrow {
            image: none;
            width: 0px;
            height: 0px;
        }
        QCalendarWidget QAbstractItemView {
            background: #ffffff;
            color: #152232;
            selection-background-color: #2f6fb0;
        }
        QCalendarWidget QWidget {
            background: #ffffff;
            color: #152232;
        }
        QCheckBox#formSwitch {
            color: #153250;
            font-size: 13px;
            font-weight: 600;
            spacing: 10px;
            padding: 4px 0;
        }
        QCheckBox#formSwitch[state="off"] {
            color: #8d2323;
        }
        QCheckBox#formSwitch[state="on"] {
            color: #1f6a38;
        }
        QCheckBox#formSwitch::indicator {
            width: 42px;
            height: 24px;
            border-radius: 12px;
            border: 1px solid #c9d6e3;
            background: #d9e2eb;
        }
        QCheckBox#formSwitch::indicator:unchecked {
            background: #fde4e4;
            border: 1px solid #cc4b4b;
            image: none;
        }
        QCheckBox#formSwitch::indicator:checked {
            background: #1f6a38;
            border: 1px solid #1f6a38;
            image: none;
        }
        QScrollArea#fieldScroll {
            background: #f7fbff;
            border-radius: 18px;
            border: none;
        }
        QWidget#fieldScrollViewport {
            background: #f7fbff;
            border-radius: 18px;
        }
        QWidget#fieldEditorCanvas {
            background: #f7fbff;
        }
        QSplitter::handle {
            background: #d7e0ea;
            border-radius: 4px;
            margin: 8px 0;
        }
        """

    @staticmethod
    def _dark_stylesheet() -> str:
        return """
        QWidget#appRoot {
            background: #1a1d23;
            color: #d4dae3;
            font-size: 13px;
        }
        QFrame[surface="hero"] {
            background: qlineargradient(
                x1: 0, y1: 0, x2: 1, y2: 1,
                stop: 0 #242a32,
                stop: 0.42 #1f242c,
                stop: 1 #1b2027
            );
            border: 1px solid #343b46;
            border-radius: 26px;
        }
        QFrame#heroLogoShell {
            background: #f7f9fc;
            border: 1px solid #3c4450;
            border-radius: 28px;
        }
        QFrame[surface="heroSummary"] {
            background: rgba(32, 37, 45, 0.92);
            border: 1px solid #323a46;
            border-radius: 20px;
        }
        QFrame[surface="heroActions"] {
            background: rgba(31, 36, 44, 0.9);
            border: 1px solid #323a46;
            border-radius: 20px;
        }
        QFrame[surface="heroUtility"] {
            background: rgba(30, 36, 44, 0.9);
            border: 1px solid #353e4b;
            border-radius: 18px;
        }
        QFrame[surface="card"] {
            background: #22262e;
            border: 1px solid #333842;
            border-radius: 22px;
        }
        QFrame[surface="subtle"] {
            background: #1e2128;
            border: 1px solid #2e333c;
            border-radius: 18px;
        }
        QFrame[surface="section"] {
            background: #22262e;
            border: 1px solid #333842;
            border-radius: 20px;
        }
        QFrame[surface="fieldCard"] {
            background: #272b34;
            border: 1px solid #333842;
            border-radius: 16px;
        }
        QFrame[surface="info"] {
            background: #1c2633;
            border: 1px solid #2a3a4d;
            border-radius: 18px;
        }
        QLabel#heroTitle {
            background: transparent;
            color: #eef2f8;
            font-size: 28px;
            font-weight: 800;
        }
        QLabel#heroKicker {
            background: transparent;
            color: #89a1bd;
            font-size: 11px;
            font-weight: 800;
        }
        QLabel#heroSubtitle {
            background: transparent;
            color: #90a0b3;
            font-size: 13px;
        }
        QLabel#heroLogo {
            background: transparent;
            border: none;
        }
        QLabel#sectionTitle {
            background: transparent;
            color: #dce2ea;
            font-size: 18px;
            font-weight: 700;
        }
        QLabel#fieldTitle {
            background: transparent;
            color: #cdd5e0;
            font-size: 15px;
            font-weight: 700;
        }
        QLabel#cardTitle {
            background: transparent;
            color: #e1e8f1;
            font-size: 16px;
            font-weight: 800;
        }
        QLabel#panelTitle {
            background: transparent;
            color: #dce4f0;
            font-size: 21px;
            font-weight: 700;
        }
        QLabel#cardValue {
            background: transparent;
            color: #c8d0dc;
            font-size: 13px;
            font-weight: 600;
        }
        QLabel[role="eyebrow"] {
            background: transparent;
            color: #8494a8;
            font-size: 11px;
            font-weight: 700;
        }
        QLabel[role="muted"] {
            background: transparent;
            color: #7a8899;
        }
        QLabel[role="chip"] {
            background: rgba(46, 53, 64, 0.9);
            border: 1px solid #404859;
            border-radius: 13px;
            color: #b6c4d4;
            font-weight: 700;
            padding: 6px 11px;
        }
        QLabel[role="statusChip"] {
            border-radius: 12px;
            font-weight: 700;
            padding: 6px 10px;
        }
        QLabel[role="statusChip"][state="idle"] {
            background: #272b34;
            border: 1px solid #3a4050;
            color: #8494a8;
        }
        QLabel[role="statusChip"][state="loading"] {
            background: #332d1a;
            border: 1px solid #5a4a1a;
            color: #d4a832;
        }
        QLabel[role="statusChip"][state="ready"] {
            background: #1a3326;
            border: 1px solid #2a5a3d;
            color: #4caf6a;
        }
        QLabel[role="statusChip"][state="warning"] {
            background: #33281a;
            border: 1px solid #5a3d1a;
            color: #d4883a;
        }
        QLabel[role="statusChip"][state="error"] {
            background: #331a1a;
            border: 1px solid #5a2a2a;
            color: #d45050;
        }
        QPushButton {
            background: #2a2e38;
            border: 1px solid #3a4050;
            border-radius: 14px;
            color: #c8d0dc;
            font-size: 12px;
            font-weight: 700;
            padding: 9px 16px;
        }
        QPushButton:hover {
            background: #333844;
        }
        QPushButton:pressed {
            background: #3a4050;
        }
        QPushButton[kind="primary"] {
            background: #2563a8;
            border: 1px solid #2563a8;
            color: #ffffff;
        }
        QPushButton[kind="primary"]:hover {
            background: #1d5494;
        }
        QPushButton[kind="secondary"] {
            background: #1e2838;
            border: 1px solid #2a3a4d;
            color: #9ab4d0;
        }
        QPushButton[kind="secondary"]:hover {
            background: #253348;
        }
        QPushButton[kind="ghost"] {
            background: #22262e;
            border: 1px dashed #3a4050;
            color: #7a8899;
        }
        QPushButton[kind="ghost"]:hover {
            background: #2a2e38;
        }
        QLineEdit, QTextEdit {
            background: #1e2128;
            border: 1px solid #333842;
            border-radius: 14px;
            color: #d4dae3;
            padding: 10px 12px;
            selection-background-color: #2563a8;
            selection-color: #ffffff;
        }
        QLineEdit:focus, QTextEdit:focus {
            background: #22262e;
            border: 1px solid #2563a8;
        }
        QDateEdit {
            background: #1e2128;
            border: 1px solid #333842;
            border-radius: 14px;
            color: #d4dae3;
            padding: 5px 12px;
            selection-background-color: #2563a8;
            selection-color: #ffffff;
        }
        QDateEdit:focus {
            background: #22262e;
            border: 1px solid #2563a8;
        }
        QDateEdit::drop-down {
            border: none;
            background: transparent;
            width: 0px;
        }
        QDateEdit::down-arrow {
            image: none;
            width: 0px;
            height: 0px;
        }
        QCalendarWidget QAbstractItemView {
            background: #22262e;
            color: #d4dae3;
            selection-background-color: #2563a8;
        }
        QCalendarWidget QWidget {
            background: #22262e;
            color: #d4dae3;
        }
        QCheckBox#formSwitch {
            color: #c8d0dc;
            font-size: 13px;
            font-weight: 600;
            spacing: 10px;
            padding: 4px 0;
        }
        QCheckBox#formSwitch[state="off"] {
            color: #d45050;
        }
        QCheckBox#formSwitch[state="on"] {
            color: #4caf6a;
        }
        QCheckBox#formSwitch::indicator {
            width: 42px;
            height: 24px;
            border-radius: 12px;
            border: 1px solid #3a4050;
            background: #333842;
        }
        QCheckBox#formSwitch::indicator:unchecked {
            background: #3d2020;
            border: 1px solid #6a3030;
            image: none;
        }
        QCheckBox#formSwitch::indicator:checked {
            background: #1f6a38;
            border: 1px solid #2a8a4a;
            image: none;
        }
        QScrollArea#fieldScroll {
            background: #1e2128;
            border-radius: 18px;
            border: none;
        }
        QWidget#fieldScrollViewport {
            background: #1e2128;
            border-radius: 18px;
        }
        QWidget#fieldEditorCanvas {
            background: #1e2128;
        }
        QSplitter::handle {
            background: #333842;
            border-radius: 4px;
            margin: 8px 0;
        }
        """
