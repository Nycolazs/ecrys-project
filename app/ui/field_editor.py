from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, Signal, QDate
from PySide6.QtGui import QColor, QCursor, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
    QDateEdit,
)

import app.config.ui_fields as editable_cfg
from app.models.entities import EditableField


class ToggleSwitch(QCheckBox):
    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("formSwitch")
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setMinimumHeight(34)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        text_width = self.fontMetrics().horizontalAdvance(self.text())
        return QSize(74 + 12 + text_width, 34)

    def hitButton(self, pos) -> bool:  # type: ignore[override]
        return self.rect().contains(pos)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        _ = event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        if not self.isEnabled():
            painter.setOpacity(0.65)

        rect = self.rect().adjusted(0, 0, -1, -1)
        track_width = 54
        track_height = 30
        track_rect = QRectF(
            rect.left() + 1,
            rect.top() + (rect.height() - track_height) / 2,
            track_width,
            track_height,
        )

        if self.isChecked():
            track_fill = QColor("#1f6a38")
            track_border = QColor("#1a5a31")
            knob_border = QColor("#d4e7da")
            text_color = QColor("#1f6a38")
        else:
            track_fill = QColor("#fff1f1")
            track_border = QColor("#d64b4b")
            knob_border = QColor("#efb3b3")
            text_color = QColor("#8d2323")

        painter.setPen(QPen(track_border, 1.5))
        painter.setBrush(track_fill)
        painter.drawRoundedRect(track_rect, track_height / 2, track_height / 2)

        knob_size = 22
        knob_x = track_rect.right() - knob_size - 4 if self.isChecked() else track_rect.left() + 4
        knob_y = track_rect.top() + (track_height - knob_size) / 2
        knob_rect = QRectF(knob_x, knob_y, knob_size, knob_size)

        painter.setPen(QPen(knob_border, 1))
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(knob_rect)

        label_rect = rect.adjusted(track_width + 12, 0, 0, 0)
        painter.setPen(text_color)
        painter.setFont(self.font())
        painter.drawText(label_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())


class FieldEditorWidget(QWidget):
    fieldsChanged = Signal()
    imagePickRequested = Signal(str)
    imageClearRequested = Signal(str)
    weathersparkChartRequested = Signal(str, str, int, str)  # date_text, group_id, entry_index, image_field_id

    def __init__(
        self,
        fields: tuple[EditableField, ...],
        parent: QWidget | None = None,
        *,
        weatherspark_enabled: bool = True,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("fieldEditorCanvas")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._fields = fields
        self._weatherspark_enabled = weatherspark_enabled
        self._line_edits: dict[str, QLineEdit] = {}
        self._text_edits: dict[str, QTextEdit] = {}
        self._switches: dict[str, QCheckBox] = {}
        self._ui_item_field_ids: dict[str, list[str]] = {}
        self._field_fallback_preview_value: dict[str, str] = {}
        self._image_caption_labels: dict[str, QLabel] = {}
        self._entry_editors: dict[str, list[dict[str, object]]] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(16)

        matched_fields_by_item_id: dict[str, list[EditableField]] = {}
        for field in fields:
            rule = editable_cfg.text_rule_for_field(field)
            if not rule:
                continue
            item_id = editable_cfg.text_rule_item_id(rule)
            matched_fields_by_item_id.setdefault(item_id, []).append(field)

        configured_categories = {str(item.get("category", "general")) for item in editable_cfg.EDITABLE_ITEMS}

        if not configured_categories:
            root.addWidget(self._build_empty_state())
            root.addStretch(1)
            return

        ordered_categories = sorted(
            configured_categories,
            key=lambda c: (
                editable_cfg.CATEGORY_ORDER.index(c) if c in editable_cfg.CATEGORY_ORDER else 999,
                c,
            ),
        )

        for category in ordered_categories:
            section_items = editable_cfg.items_for_category(category)
            if not section_items:
                continue

            section_card = QFrame()
            section_card.setProperty("surface", "section")
            section_layout = QVBoxLayout(section_card)
            section_layout.setContentsMargins(18, 18, 18, 18)
            section_layout.setSpacing(12)

            header_row = QHBoxLayout()
            header_row.setSpacing(10)

            title = QLabel(editable_cfg.section_title(category))
            title.setObjectName("sectionTitle")
            title.setWordWrap(True)
            header_row.addWidget(title, 1)

            count_badge = QLabel(f"{len(section_items)} item{'s' if len(section_items) != 1 else ''}")
            count_badge.setProperty("role", "chip")
            header_row.addWidget(count_badge, 0, Qt.AlignmentFlag.AlignRight)
            section_layout.addLayout(header_row)

            description = editable_cfg.section_description(category)
            if description:
                description_label = QLabel(description)
                description_label.setProperty("role", "muted")
                description_label.setWordWrap(True)
                section_layout.addWidget(description_label)

            for item in section_items:
                item_type = str(item.get("type", "text"))
                if item_type == "text":
                    self._add_text_card(section_layout, item, matched_fields_by_item_id)
                elif item_type == "image":
                    self._add_image_card(section_layout, item)
                elif item_type == "switch":
                    self._add_switch_card(section_layout, item)
                elif item_type == "repeatable_group":
                    self._add_repeatable_card(section_layout, item)

            root.addWidget(section_card)

        root.addStretch(1)

    def field_values(self) -> dict[str, str]:
        values: dict[str, str] = {}
        for ui_item_id, editor in self._line_edits.items():
            text = editor.text().strip()
            fallback = self._field_fallback_preview_value.get(ui_item_id, "")
            final_value = text or fallback
            for field_id in self._ui_item_field_ids.get(ui_item_id, []):
                values[field_id] = final_value
        for ui_item_id, editor in self._text_edits.items():
            text = editor.toPlainText().strip()
            fallback = self._field_fallback_preview_value.get(ui_item_id, "")
            final_value = text or fallback
            for field_id in self._ui_item_field_ids.get(ui_item_id, []):
                values[field_id] = final_value
        return values

    def repeatable_entry_values(self) -> dict[str, list[dict[str, str]]]:
        result: dict[str, list[dict[str, str]]] = {}
        for group_id, entries in self._entry_editors.items():
            entry_list: list[dict[str, str]] = []
            for entry_dict in entries:
                vals: dict[str, str] = {}
                for field_id, widget in entry_dict.items():
                    if str(field_id).startswith("__"):
                        continue
                    if isinstance(widget, QLineEdit):
                        vals[field_id] = widget.text().strip()
                    elif isinstance(widget, QTextEdit):
                        vals[field_id] = widget.toPlainText().strip()
                    elif isinstance(widget, QDateEdit):
                        vals[field_id] = widget.date().toString("dd/MM/yyyy")
                    elif isinstance(widget, str):
                        vals[field_id] = widget.strip()
                entry_list.append(vals)
            result[group_id] = entry_list
        return result

    def set_repeatable_image_path(
        self,
        group_id: str,
        entry_index: int,
        field_id: str,
        path: Path | None,
    ) -> None:
        entries = self._entry_editors.get(group_id, [])
        if entry_index < 0 or entry_index >= len(entries):
            return
        entry = entries[entry_index]
        key = str(field_id).strip()
        if not key:
            return
        entry[key] = str(path) if path is not None else ""
        caption = entry.get(f"__caption__{key}")
        if isinstance(caption, QLabel):
            caption.setText(f"Imagem: {path.name}" if path is not None else "Nenhuma imagem selecionada")
        self._notify_fields_changed()

    def set_repeatable_image_caption(
        self,
        group_id: str,
        entry_index: int,
        field_id: str,
        text: str,
    ) -> None:
        entries = self._entry_editors.get(group_id, [])
        if entry_index < 0 or entry_index >= len(entries):
            return
        entry = entries[entry_index]
        key = str(field_id).strip()
        if not key:
            return
        caption = entry.get(f"__caption__{key}")
        if isinstance(caption, QLabel):
            caption.setText(text)

    def linked_groups(self) -> dict[str, bool]:
        return {}

    def switch_values(self) -> dict[str, bool]:
        return {item_id: checkbox.isChecked() for item_id, checkbox in self._switches.items()}

    def ui_value(self, item_id: str) -> str:
        line = self._line_edits.get(item_id)
        if line is not None:
            return line.text().strip()
        text = self._text_edits.get(item_id)
        if text is not None:
            return text.toPlainText().strip()
        return ""

    def set_image_caption(self, action: str, text: str) -> None:
        label = self._image_caption_labels.get(action)
        if label is not None:
            label.setText(text)

    def _build_empty_state(self) -> QFrame:
        empty_card = QFrame()
        empty_card.setProperty("surface", "info")
        empty_layout = QVBoxLayout(empty_card)
        empty_layout.setContentsMargins(18, 18, 18, 18)
        empty_layout.setSpacing(6)

        title = QLabel("Nenhum item configurado")
        title.setObjectName("fieldTitle")
        title.setWordWrap(True)

        hint = QLabel(
            "Abra app/config/ui_fields.py e adicione itens em EDITABLE_ITEMS com "
            "text_field(...), image_field(...), switch_field(...) ou repeatable_group(...)."
        )
        hint.setProperty("role", "muted")
        hint.setWordWrap(True)

        empty_layout.addWidget(title)
        empty_layout.addWidget(hint)
        return empty_card

    def _add_text_card(
        self,
        section_layout: QVBoxLayout,
        rule: dict[str, object],
        matched_fields_by_item_id: dict[str, list[EditableField]],
    ) -> None:
        ui_item_id = editable_cfg.text_rule_item_id(rule)
        group_fields = matched_fields_by_item_id.get(ui_item_id, [])
        field = group_fields[0] if group_fields else None
        self._ui_item_field_ids[ui_item_id] = [f.field_id for f in group_fields]

        total_occurrences = sum(f.occurrence_count for f in group_fields)
        force_multiline = bool(rule.get("multiline", False))
        initial_text, fallback = self._initial_and_fallback(field, rule)
        base_preview = field.value if field is not None else initial_text or fallback
        is_long = force_multiline or "\n" in base_preview or len(base_preview) > 80

        card = self._create_field_card()
        card_layout = card.layout()
        assert isinstance(card_layout, QVBoxLayout)

        card_header = QHBoxLayout()
        card_header.setSpacing(10)

        title_text = str(rule.get("title", field.label if field is not None else "Campo"))
        title_label = QLabel(title_text)
        title_label.setObjectName("fieldTitle")
        title_label.setWordWrap(True)
        title_label.setTextFormat(Qt.PlainText)
        card_header.addWidget(title_label, 1)

        target = editable_cfg.text_rule_target(rule)
        target_kind = str(target.get("kind", ""))
        hide_status_hint = bool(rule.get("hide_status_hint", False))

        if not hide_status_hint and not group_fields and target_kind == "draft":
            badge = QLabel("rascunho")
            badge.setProperty("role", "chip")
            card_header.addWidget(badge, 0, Qt.AlignmentFlag.AlignRight)
        elif not hide_status_hint and not group_fields:
            badge = QLabel("sem vínculo")
            badge.setProperty("role", "chip")
            card_header.addWidget(badge, 0, Qt.AlignmentFlag.AlignRight)
        elif not hide_status_hint and total_occurrences > 1:
            badge = QLabel(f"{total_occurrences} ocorrências")
            badge.setProperty("role", "chip")
            card_header.addWidget(badge, 0, Qt.AlignmentFlag.AlignRight)

        card_layout.addLayout(card_header)

        description_text = str(rule.get("description", "")).strip()
        if description_text:
            description_label = QLabel(description_text)
            description_label.setProperty("role", "muted")
            description_label.setWordWrap(True)
            card_layout.addWidget(description_label)

        if not hide_status_hint:
            if field is None and target_kind == "draft":
                meta_text = "Item criado na interface. Defina o target depois para alterar o documento."
            elif field is None:
                meta_text = "Target configurado, mas nenhum campo detectado do template corresponde a ele."
            else:
                meta_text = field.occurrences[0].location.display()
                if total_occurrences > 1:
                    meta_text = f"{meta_text} · repetido em {total_occurrences} pontos"
            hint_label = QLabel(meta_text)
            hint_label.setProperty("role", "muted")
            hint_label.setWordWrap(True)
            card_layout.addWidget(hint_label)

        placeholder = str(rule.get("placeholder", ""))
        if is_long:
            editor = QTextEdit()
            editor.setPlainText(initial_text)
            editor.setPlaceholderText(placeholder)
            editor.setMinimumHeight(110)
            editor.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.MinimumExpanding)
            editor.textChanged.connect(self._notify_fields_changed)
            self._text_edits[ui_item_id] = editor
            card_layout.addWidget(editor)
        else:
            editor = QLineEdit(initial_text)
            editor.setPlaceholderText(placeholder or fallback)
            editor.setMinimumHeight(44)
            editor.textChanged.connect(lambda _text: self._notify_fields_changed())
            self._line_edits[ui_item_id] = editor
            card_layout.addWidget(editor)

        if fallback:
            self._field_fallback_preview_value[ui_item_id] = fallback

        if field is not None and total_occurrences > 1:
            all_locations: list[str] = []
            seen_locations: set[str] = set()
            for grouped_field in group_fields:
                for occ in grouped_field.occurrences:
                    display = occ.location.display()
                    if display in seen_locations:
                        continue
                    seen_locations.add(display)
                    all_locations.append(display)

            locations_label = QLabel("Usado em: " + " | ".join(all_locations[:5]))
            locations_label.setProperty("role", "muted")
            locations_label.setWordWrap(True)
            card_layout.addWidget(locations_label)

        section_layout.addWidget(card)

    def _add_image_card(self, section_layout: QVBoxLayout, image_item: dict[str, object]) -> None:
        target = image_item.get("target")
        target_kind = str(target.get("kind", "")) if isinstance(target, dict) else ""
        action = editable_cfg.image_item_action(image_item) if target_kind != "draft" else ""
        title_text = str(image_item.get("title", "Imagem"))
        description = str(image_item.get("description", ""))
        pick_button_text = str(image_item.get("pick_button_text", "Selecionar imagem"))
        clear_button_text = str(image_item.get("clear_button_text", "Limpar"))

        card = self._create_field_card()
        card_layout = card.layout()
        assert isinstance(card_layout, QVBoxLayout)

        header = QHBoxLayout()
        header.setSpacing(10)

        title = QLabel(title_text)
        title.setObjectName("fieldTitle")
        title.setWordWrap(True)
        title.setTextFormat(Qt.PlainText)
        header.addWidget(title, 1)

        if target_kind == "draft":
            draft_badge = QLabel("rascunho")
            draft_badge.setProperty("role", "chip")
            header.addWidget(draft_badge, 0, Qt.AlignmentFlag.AlignRight)

        card_layout.addLayout(header)

        if description:
            desc = QLabel(description)
            desc.setProperty("role", "muted")
            desc.setWordWrap(True)
            card_layout.addWidget(desc)

        if target_kind == "draft":
            target_label = QLabel("Upload local ativo. O vínculo com o documento pode ser definido depois.")
            target_label.setProperty("role", "muted")
            target_label.setWordWrap(True)
            card_layout.addWidget(target_label)

        empty_text = "Nenhuma imagem selecionada"
        caption = QLabel(empty_text)
        caption.setProperty("role", "muted")
        caption.setWordWrap(True)
        if action:
            self._image_caption_labels[action] = caption
        card_layout.addWidget(caption)

        buttons_row = QHBoxLayout()
        buttons_row.setSpacing(10)

        pick_btn = QPushButton(pick_button_text)
        pick_btn.setProperty("kind", "secondary")
        pick_btn.setMinimumHeight(40)
        pick_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        if action:
            pick_btn.clicked.connect(lambda _checked=False, a=action: self.imagePickRequested.emit(a))
        else:
            pick_btn.clicked.connect(lambda _checked=False, label=caption: self._pick_local_image(label))

        clear_btn = QPushButton(clear_button_text)
        clear_btn.setProperty("kind", "ghost")
        clear_btn.setMinimumHeight(40)
        clear_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        if action:
            clear_btn.clicked.connect(lambda _checked=False, a=action: self.imageClearRequested.emit(a))
        else:
            clear_btn.clicked.connect(lambda _checked=False, label=caption, text=empty_text: self._clear_local_image(label, text))

        buttons_row.addWidget(pick_btn)
        buttons_row.addWidget(clear_btn)
        buttons_row.addStretch(1)
        card_layout.addLayout(buttons_row)

        section_layout.addWidget(card)

    def _add_switch_card(self, section_layout: QVBoxLayout, item: dict[str, object]) -> None:
        card = self._create_field_card()
        card_layout = card.layout()
        assert isinstance(card_layout, QVBoxLayout)

        header = QHBoxLayout()
        header.setSpacing(10)

        title = QLabel(str(item.get("title", "Switch")))
        title.setObjectName("fieldTitle")
        title.setWordWrap(True)
        header.addWidget(title, 1)

        badge = QLabel("rascunho")
        badge.setProperty("role", "chip")
        header.addWidget(badge, 0, Qt.AlignmentFlag.AlignRight)
        card_layout.addLayout(header)

        description = str(item.get("description", "")).strip()
        if description:
            desc = QLabel(description)
            desc.setProperty("role", "muted")
            desc.setWordWrap(True)
            card_layout.addWidget(desc)

        hint = QLabel("Controle pronto na interface. O vínculo com o documento pode ser feito depois.")
        hint.setProperty("role", "muted")
        hint.setWordWrap(True)
        card_layout.addWidget(hint)

        switch = ToggleSwitch(str(item.get("switch_label", "Ativar")))
        switch.setChecked(bool(item.get("initial_value", False)))
        item_id = str(item.get("item_id", "")).strip()
        if item_id:
            self._switches[item_id] = switch
        self._set_switch_state(switch, switch.isChecked())
        switch.stateChanged.connect(lambda _state, checkbox=switch: self._on_switch_changed(checkbox))
        card_layout.addWidget(switch)

        section_layout.addWidget(card)

    def _add_repeatable_card(self, section_layout: QVBoxLayout, item: dict[str, object]) -> None:
        card = self._create_field_card()
        card_layout = card.layout()
        assert isinstance(card_layout, QVBoxLayout)

        header = QHBoxLayout()
        header.setSpacing(10)

        title = QLabel(str(item.get("title", "Lista")))
        title.setObjectName("fieldTitle")
        title.setWordWrap(True)
        header.addWidget(title, 1)

        count_badge = QLabel("0 itens")
        count_badge.setProperty("role", "chip")
        header.addWidget(count_badge, 0, Qt.AlignmentFlag.AlignRight)
        card_layout.addLayout(header)

        description = str(item.get("description", "")).strip()
        if description:
            desc = QLabel(description)
            desc.setProperty("role", "muted")
            desc.setWordWrap(True)
            card_layout.addWidget(desc)

        hint = QLabel("Os itens desta lista são locais da interface por enquanto.")
        hint.setProperty("role", "muted")
        hint.setWordWrap(True)
        card_layout.addWidget(hint)

        entries_layout = QVBoxLayout()
        entries_layout.setSpacing(10)
        card_layout.addLayout(entries_layout)

        entry_title = str(item.get("entry_title", "Item"))
        add_button_text = str(item.get("add_button_text", "Adicionar item"))
        field_specs = [dict(field) for field in item.get("fields", [])]
        initial_items = int(item.get("initial_items", 1))

        entry_frames: list[QFrame] = []
        entry_labels: list[QLabel] = []
        remove_buttons: list[QPushButton] = []

        ui_item_id = str(item.get("item_id", "")).strip()
        entry_widget_lists: list[dict[str, QWidget]] = []
        if ui_item_id:
            self._entry_editors[ui_item_id] = entry_widget_lists

        def refresh_entries() -> None:
            total = len(entry_frames)
            count_badge.setText(f"{total} item{'s' if total != 1 else ''}")
            for index, label in enumerate(entry_labels, start=1):
                label.setText(f"{entry_title} {index}")
            allow_remove = total > 1
            for button in remove_buttons:
                button.setEnabled(allow_remove)
                button.setCursor(
                    QCursor(Qt.CursorShape.PointingHandCursor if allow_remove else Qt.CursorShape.ArrowCursor)
                )

        def remove_entry(
            entry_frame: QFrame,
            entry_label: QLabel,
            remove_button: QPushButton,
            field_widgets_ref: dict[str, QWidget],
        ) -> None:
            entries_layout.removeWidget(entry_frame)
            entry_frame.deleteLater()
            if entry_frame in entry_frames:
                entry_frames.remove(entry_frame)
            if entry_label in entry_labels:
                entry_labels.remove(entry_label)
            if remove_button in remove_buttons:
                remove_buttons.remove(remove_button)
            if field_widgets_ref in entry_widget_lists:
                entry_widget_lists.remove(field_widgets_ref)
            refresh_entries()
            self._notify_fields_changed()

        def add_entry() -> None:
            field_widgets: dict[str, object] = {}
            field_widgets["__group_id"] = ui_item_id
            entry_widget_lists.append(field_widgets)

            entry_frame = QFrame()
            entry_frame.setProperty("surface", "subtle")
            entry_layout = QVBoxLayout(entry_frame)
            entry_layout.setContentsMargins(12, 12, 12, 12)
            entry_layout.setSpacing(10)

            entry_header = QHBoxLayout()
            entry_header.setSpacing(10)

            entry_label = QLabel()
            entry_label.setObjectName("cardTitle")
            entry_header.addWidget(entry_label, 1)

            remove_button = QPushButton("Remover")
            remove_button.setProperty("kind", "ghost")
            remove_button.setMinimumHeight(34)
            remove_button.clicked.connect(
                lambda _checked=False, frame=entry_frame, label=entry_label, button=remove_button, fw=field_widgets: remove_entry(
                    frame,
                    label,
                    button,
                    fw,
                )
            )
            entry_header.addWidget(remove_button, 0, Qt.AlignmentFlag.AlignRight)
            entry_layout.addLayout(entry_header)

            for field_spec in field_specs:
                self._add_repeatable_subfield(entry_layout, field_spec, field_widgets)

            entries_layout.addWidget(entry_frame)
            entry_frames.append(entry_frame)
            entry_labels.append(entry_label)
            remove_buttons.append(remove_button)
            refresh_entries()

        add_btn = QPushButton(add_button_text)
        add_btn.setProperty("kind", "secondary")
        add_btn.setMinimumHeight(38)
        add_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        add_btn.clicked.connect(lambda _checked=False: (add_entry(), self._notify_fields_changed()))

        for _ in range(initial_items):
            add_entry()

        card_layout.addWidget(add_btn, 0, Qt.AlignmentFlag.AlignLeft)
        section_layout.addWidget(card)

    def _add_repeatable_subfield(self, entry_layout: QVBoxLayout, field_spec: dict[str, object], field_widgets=None) -> None:
        field_type = str(field_spec.get("type", "text"))
        if field_type == "heading":
            heading = QLabel(str(field_spec.get("title", "Seção")))
            heading.setObjectName("cardTitle")
            heading.setWordWrap(True)
            entry_layout.addWidget(heading)

            description = str(field_spec.get("description", "")).strip()
            if description:
                desc = QLabel(description)
                desc.setProperty("role", "muted")
                desc.setWordWrap(True)
                entry_layout.addWidget(desc)
            return

        title = QLabel(str(field_spec.get("title", "Campo")))
        title.setObjectName("fieldTitle")
        title.setWordWrap(True)
        entry_layout.addWidget(title)

        description = str(field_spec.get("description", "")).strip()
        if description:
            desc = QLabel(description)
            desc.setProperty("role", "muted")
            desc.setWordWrap(True)
            entry_layout.addWidget(desc)

        if field_type == "image":
            action = str(field_spec.get("action", ""))
            has_weatherspark = bool(field_spec.get("weatherspark_button", False))
            empty_text = "Nenhuma imagem selecionada"
            image_field_id = str(field_spec.get("field_id", "")).strip()

            caption = QLabel(empty_text)
            caption.setProperty("role", "muted")
            caption.setWordWrap(True)
            if field_widgets is not None and image_field_id:
                field_widgets[image_field_id] = ""
                field_widgets[f"__caption__{image_field_id}"] = caption
            entry_layout.addWidget(caption)

            buttons_row = QHBoxLayout()
            buttons_row.setSpacing(10)

            pick_btn = QPushButton(str(field_spec.get("pick_button_text", "Selecionar imagem")))
            pick_btn.setProperty("kind", "secondary")
            pick_btn.setMinimumHeight(36)
            pick_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            pick_btn.clicked.connect(
                lambda _checked=False, label=caption, fw=field_widgets, f_id=image_field_id, text=empty_text:
                self._pick_repeatable_image(label, fw, f_id, text)
            )

            clear_btn = QPushButton(str(field_spec.get("clear_button_text", "Limpar")))
            clear_btn.setProperty("kind", "ghost")
            clear_btn.setMinimumHeight(36)
            clear_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            clear_btn.clicked.connect(
                lambda _checked=False, label=caption, fw=field_widgets, f_id=image_field_id, text=empty_text:
                self._clear_repeatable_image(label, fw, f_id, text)
            )

            buttons_row.addWidget(pick_btn)
            buttons_row.addWidget(clear_btn)

            if has_weatherspark and self._weatherspark_enabled:
                ws_btn = QPushButton("Carregar do Weatherspark")
                ws_btn.setProperty("kind", "secondary")
                ws_btn.setMinimumHeight(36)
                ws_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
                # Buscar a data da medição nesta entrada específica (field_widgets)
                ws_btn.clicked.connect(
                    lambda _checked=False, fw=field_widgets, f_id=image_field_id:
                    self._on_weatherspark_click_with_widgets(fw, f_id)
                )
                buttons_row.addWidget(ws_btn)

            buttons_row.addStretch(1)
            entry_layout.addLayout(buttons_row)
            return

        placeholder = str(field_spec.get("placeholder", ""))
        is_multiline = bool(field_spec.get("multiline", False))
        is_date = field_type == "date"
        
        if is_date:
            editor = QDateEdit()
            editor.setCalendarPopup(True)
            editor.setDate(QDate.currentDate())
            editor.setMinimumHeight(40)
            editor.setMaximumWidth(200)
            editor.setDisplayFormat("dd/MM/yyyy")
            editor.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            editor.dateChanged.connect(lambda _date: self._notify_fields_changed())
            entry_layout.addWidget(editor)
        elif is_multiline:
            editor = QTextEdit()
            editor.setPlaceholderText(placeholder)
            editor.setMinimumHeight(96)
            editor.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.MinimumExpanding)
            editor.textChanged.connect(self._notify_fields_changed)
            entry_layout.addWidget(editor)
        else:
            editor = QLineEdit()
            editor.setPlaceholderText(placeholder)
            editor.setMinimumHeight(40)
            editor.textChanged.connect(lambda _text: self._notify_fields_changed())
            entry_layout.addWidget(editor)

        if field_widgets is not None and field_spec.get("field_id"):
            field_widgets[str(field_spec["field_id"])] = editor

    def _create_field_card(self) -> QFrame:
        card = QFrame()
        card.setProperty("surface", "fieldCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(14, 14, 14, 14)
        card_layout.setSpacing(8)
        return card

    def _pick_local_image(self, caption_label: QLabel) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Selecionar imagem",
            str(Path.cwd()),
            "Imagens (*.png *.jpg *.jpeg *.webp *.bmp *.svg)",
        )
        if not file_path:
            return
        caption_label.setText(f"Imagem: {Path(file_path).name}")
        self._notify_fields_changed()

    def _clear_local_image(self, caption_label: QLabel, empty_text: str) -> None:
        caption_label.setText(empty_text)
        self._notify_fields_changed()

    def _pick_repeatable_image(
        self,
        caption_label: QLabel,
        field_widgets: dict[str, object] | None,
        field_id: str,
        empty_text: str,
    ) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Selecionar imagem",
            str(Path.cwd()),
            "Imagens (*.png *.jpg *.jpeg *.webp *.bmp *.svg)",
        )
        if not file_path:
            return
        path = Path(file_path)
        caption_label.setText(f"Imagem: {path.name}")
        if field_widgets is not None and field_id:
            field_widgets[field_id] = str(path)
        self._notify_fields_changed()

    def _clear_repeatable_image(
        self,
        caption_label: QLabel,
        field_widgets: dict[str, object] | None,
        field_id: str,
        empty_text: str,
    ) -> None:
        caption_label.setText(empty_text)
        if field_widgets is not None and field_id:
            field_widgets[field_id] = ""
        self._notify_fields_changed()

    def _on_switch_changed(self, checkbox: QCheckBox) -> None:
        self._set_switch_state(checkbox, checkbox.isChecked())
        self._notify_fields_changed()

    def _set_switch_state(self, checkbox: QCheckBox, is_checked: bool) -> None:
        checkbox.setProperty("state", "on" if is_checked else "off")
        checkbox.style().unpolish(checkbox)
        checkbox.style().polish(checkbox)
        checkbox.update()

    def _initial_and_fallback(
        self,
        field: EditableField | None,
        rule: dict[str, object] | None,
    ) -> tuple[str, str]:
        if not rule:
            return (field.value if field is not None else ""), ""

        if callable(rule.get("initial_value_factory")):
            value = str(rule["initial_value_factory"]())
            fallback = str(rule.get("preview_fallback", ""))
            return value, fallback

        if "initial_value" in rule:
            value = str(rule.get("initial_value", ""))
            fallback = str(rule.get("preview_fallback", ""))
            return value, fallback

        if field is not None:
            return field.value, str(rule.get("preview_fallback", ""))

        return "", str(rule.get("preview_fallback", ""))

    def _on_weatherspark_click(self) -> None:
        date_editor = self._line_edits.get("measurement_date")
        date_text = date_editor.text().strip() if date_editor is not None else ""
        self.weathersparkChartRequested.emit(date_text, "", -1, "")

    def _on_weatherspark_click_with_widgets(self, field_widgets: dict[str, object] | None, image_field_id: str) -> None:
        """Busca a data da medição nesta entrada repetível específica."""
        if field_widgets is None:
            # Fallback para a data global caso a entrada não tenha field_widgets
            self._on_weatherspark_click()
            return
        
        # Procurar pelo campo "measurement_date" nesta entrada
        date_editor = field_widgets.get("measurement_date")
        if isinstance(date_editor, QLineEdit):
            date_text = date_editor.text().strip()
            group_id = str(field_widgets.get("__group_id", ""))
            entry_index = self._entry_index_for_widgets(group_id, field_widgets)
            self.weathersparkChartRequested.emit(date_text, group_id, entry_index, image_field_id)
        elif isinstance(date_editor, QDateEdit):
            date_text = date_editor.date().toString("dd/MM/yyyy")
            group_id = str(field_widgets.get("__group_id", ""))
            entry_index = self._entry_index_for_widgets(group_id, field_widgets)
            self.weathersparkChartRequested.emit(date_text, group_id, entry_index, image_field_id)
        else:
            # Se não encontrar, usar a data global como fallback
            self._on_weatherspark_click()

    def _entry_index_for_widgets(self, group_id: str, field_widgets: dict[str, object]) -> int:
        entries = self._entry_editors.get(group_id, [])
        for idx, entry in enumerate(entries):
            if entry is field_widgets:
                return idx
        return -1

    def _notify_fields_changed(self) -> None:
        self.fieldsChanged.emit()
