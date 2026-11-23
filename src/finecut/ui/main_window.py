"""Primary application window shell for Finecut."""

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QGuiApplication, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from finecut.application.document_controller import DocumentController
from finecut.domain.models import (
    BaseImage,
    CanvasDocument,
    CanvasTool,
    FontFamily,
    ImageObject,
    Point,
    Rect,
    StrokeColor,
)
from finecut.domain.ports import (
    ClipboardPort,
    ContentRemover,
    ImageExporter,
    ImageLoader,
    ScreenCapturer,
)
from finecut.infrastructure.content_remover import OpenCvContentRemover
from finecut.infrastructure.export_adapters import QtClipboardAdapter, QtFileImageExporter
from finecut.infrastructure.image_loader import (
    IMAGE_FILE_DIALOG_FILTER,
    QtFileImageLoader,
    fit_image_within_bounds,
)
from finecut.infrastructure.screen_capturer import QtScreenCapturer, crop_base_image
from finecut.ui.canvas_scene import BlueprintCanvasScene
from finecut.ui.canvas_view import BlueprintCanvasView
from finecut.ui.color_swatch_picker import ColorSwatchPicker
from finecut.ui.layer_lane import LAYER_LANE_WIDTH_PX, LayerLaneWidget
from finecut.ui.snip_overlay import SnipOverlay
from finecut.ui.toolbar_icons import (
    create_area_selection_icon,
    create_brush_icon,
    create_copy_icon,
    create_delete_icon,
    create_insert_image_icon,
    create_move_icon,
    create_new_icon,
    create_paper_sheet_icon,
    create_redo_icon,
    create_save_icon,
    create_undo_icon,
)

_TOOL_BUTTON_STYLE = """
QPushButton {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 4px;
}
QPushButton:hover {
    background-color: #F3F4F6;
    border: 1px solid #D1D5DB;
}
QPushButton:checked {
    background-color: #E5E7EB;
    border: 1px solid #9CA3AF;
}
QPushButton:checked:hover {
    background-color: #D1D5DB;
    border: 1px solid #6B7280;
}
"""


class FinecutMainWindow(QMainWindow):
    """Minimal Recorte-inspired window shell hosting the capture toolbar and canvas area."""

    def __init__(
        self,
        document_controller: DocumentController | None = None,
        screen_capturer: ScreenCapturer | None = None,
        clipboard_port: ClipboardPort | None = None,
        image_exporter: ImageExporter | None = None,
        content_remover: ContentRemover | None = None,
        image_loader: ImageLoader | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Finecut")
        self.setMinimumSize(780, 420)

        self._document_controller = document_controller or DocumentController()
        self._screen_capturer: ScreenCapturer = screen_capturer or QtScreenCapturer()
        self._clipboard_port: ClipboardPort = clipboard_port or QtClipboardAdapter()
        self._image_exporter: ImageExporter = image_exporter or QtFileImageExporter()
        self._content_remover: ContentRemover = content_remover or OpenCvContentRemover()
        self._image_loader: ImageLoader = image_loader or QtFileImageLoader()
        self._active_overlay: SnipOverlay | None = None

        self.new_snip_button = QPushButton(self)
        self.insert_image_button = QPushButton(self)
        self.move_tool_button = QPushButton(self)
        self.area_selection_tool_button = QPushButton(self)
        self.draw_tool_button = QPushButton(self)
        self.text_tool_button = QPushButton(self)
        self._tool_button_group = QButtonGroup(self)

        self.color_swatch_picker = ColorSwatchPicker(
            initial_color=self._document_controller.active_color,
            parent=self,
        )

        self.font_combo_box = QComboBox(self)
        self.undo_button = QPushButton(self)
        self.redo_button = QPushButton(self)
        self.delete_button = QPushButton(self)
        self.copy_button = QPushButton(self)
        self.save_button = QPushButton(self)

        self.canvas_scene = BlueprintCanvasScene(self)
        self.canvas_view = BlueprintCanvasView(self.canvas_scene, self)
        self.layer_lane = LayerLaneWidget(self)
        self._canvas_container = QWidget(self)
        self._central_stack = QStackedWidget(self)
        self._placeholder_widget = QWidget(self)

        self._toolbar: QToolBar | None = None
        self._build_toolbar()
        self._build_central_stack()
        self._wire_canvas_signals()
        self._register_shortcuts()
        self._sync_history_buttons()

    @property
    def document_controller(self) -> DocumentController:
        """Return the window's DocumentController instance."""
        return self._document_controller

    @property
    def active_overlay(self) -> SnipOverlay | None:
        """Return the currently open SnipOverlay if a snip is in progress."""
        return self._active_overlay

    @property
    def is_showing_canvas(self) -> bool:
        """Return True when the central stack is displaying the canvas workspace."""
        return self._central_stack.currentWidget() is self._canvas_container

    @staticmethod
    def _configure_icon_button(
        button: QPushButton,
        icon: QIcon,
        accessible_name: str,
        tooltip: str,
    ) -> None:
        button.setIcon(icon)
        button.setIconSize(QSize(20, 20))
        button.setFixedSize(QSize(34, 34))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setAccessibleName(accessible_name)
        button.setToolTip(tooltip)

    def _build_toolbar(self) -> None:
        toolbar = QToolBar("Main Toolbar", self)
        toolbar.setMovable(False)

        self._configure_icon_button(
            self.new_snip_button,
            create_new_icon(),
            "New Snip",
            "New screen capture (Ctrl+N)",
        )
        self.new_snip_button.clicked.connect(self.start_screen_snip)
        toolbar.addWidget(self.new_snip_button)

        self._configure_icon_button(
            self.insert_image_button,
            create_insert_image_icon(),
            "Insert Image",
            "Insert image as a new layer (Ctrl+I)",
        )
        self.insert_image_button.clicked.connect(
            lambda checked=False: self.insert_image_from_file()
        )
        toolbar.addWidget(self.insert_image_button)
        toolbar.addSeparator()

        self._tool_button_group.setExclusive(True)
        tool_buttons: tuple[tuple[QPushButton, CanvasTool, QIcon, str, str], ...] = (
            (
                self.move_tool_button,
                CanvasTool.MOVE,
                create_move_icon(),
                "Move",
                "Move tool (drag layers, text, and drawings)",
            ),
            (
                self.area_selection_tool_button,
                CanvasTool.AREA_SELECT,
                create_area_selection_icon(),
                "Area Selection",
                "Area Selection tool",
            ),
            (
                self.draw_tool_button,
                CanvasTool.DRAW,
                create_brush_icon(),
                "Draw",
                "Freehand Draw tool",
            ),
            (
                self.text_tool_button,
                CanvasTool.TEXT,
                create_paper_sheet_icon(),
                "Text",
                "Text tool (double-click image to add text, click outside or Enter to save)",
            ),
        )
        for button, tool, icon, accessible_name, tooltip in tool_buttons:
            button.setCheckable(True)
            self._configure_icon_button(button, icon, accessible_name, tooltip)
            button.setStyleSheet(_TOOL_BUTTON_STYLE)
            self._tool_button_group.addButton(button)
            toolbar.addWidget(button)
            button.clicked.connect(lambda checked=False, t=tool: self.set_active_tool(t))

        self.draw_tool_button.setChecked(True)
        toolbar.addSeparator()

        self.color_swatch_picker.color_selected.connect(self.set_stroke_color)
        toolbar.addWidget(self.color_swatch_picker)
        toolbar.addSeparator()

        self.font_combo_box.setToolTip("Select text font family")
        for font_family in FontFamily:
            self.font_combo_box.addItem(font_family.value)
        self.font_combo_box.currentTextChanged.connect(self._on_font_combo_text_changed)
        toolbar.addWidget(self.font_combo_box)

        spacer = QWidget(toolbar)
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)

        self._configure_icon_button(
            self.undo_button,
            create_undo_icon(),
            "Undo",
            "Undo last action (Ctrl+Z)",
        )
        self.undo_button.clicked.connect(self.undo_action)
        toolbar.addWidget(self.undo_button)

        self._configure_icon_button(
            self.redo_button,
            create_redo_icon(),
            "Redo",
            "Redo action (Ctrl+Y)",
        )
        self.redo_button.clicked.connect(self.redo_action)
        toolbar.addWidget(self.redo_button)

        self._configure_icon_button(
            self.delete_button,
            create_delete_icon(),
            "Delete",
            "Delete selected drawing or text object (Del)",
        )
        self.delete_button.clicked.connect(self.delete_selected_objects)
        toolbar.addWidget(self.delete_button)
        toolbar.addSeparator()

        self._configure_icon_button(
            self.copy_button,
            create_copy_icon(),
            "Copy",
            "Copy flattened blueprint to clipboard (Ctrl+C)",
        )
        self.copy_button.clicked.connect(self.copy_blueprint_to_clipboard)
        toolbar.addWidget(self.copy_button)

        self._configure_icon_button(
            self.save_button,
            create_save_icon(),
            "Save",
            "Save flattened blueprint to file (Ctrl+S)",
        )
        self.save_button.clicked.connect(lambda checked=False: self.save_blueprint_to_file())
        toolbar.addWidget(self.save_button)

        self.addToolBar(toolbar)
        self._toolbar = toolbar

    def _build_central_stack(self) -> None:
        layout = QVBoxLayout(self._placeholder_widget)
        prompt = QLabel(
            "Click + Novo (or press Ctrl+N) to capture a screen region and start blueprinting.",
            self._placeholder_widget,
        )
        prompt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(prompt)

        canvas_layout = QHBoxLayout(self._canvas_container)
        canvas_layout.setContentsMargins(0, 0, 0, 0)
        canvas_layout.setSpacing(0)
        canvas_layout.addWidget(self.canvas_view, 1)
        canvas_layout.addWidget(self.layer_lane, 0)

        self._central_stack.addWidget(self._placeholder_widget)
        self._central_stack.addWidget(self._canvas_container)
        self._central_stack.setCurrentWidget(self._placeholder_widget)
        self.setCentralWidget(self._central_stack)

    def _wire_canvas_signals(self) -> None:
        self.canvas_scene.stroke_completed.connect(self._on_stroke_completed)
        self.canvas_scene.text_committed.connect(self._on_text_committed)
        self.canvas_scene.object_moved.connect(self._on_object_moved)
        self.canvas_scene.image_resized.connect(self._on_image_resized)
        self.canvas_scene.object_selected.connect(self._on_canvas_object_selected)
        self.canvas_scene.layer_via_copy_requested.connect(self._on_layer_via_copy_requested)
        self.canvas_scene.remove_content_requested.connect(self._on_remove_content_requested)
        self.layer_lane.layer_visibility_toggled.connect(self._on_layer_visibility_toggled)
        self.layer_lane.layer_delete_requested.connect(self._on_layer_delete_requested)
        self.layer_lane.layer_selected.connect(self._on_layer_selected)

    def _register_shortcuts(self) -> None:
        self._new_snip_shortcut = QShortcut(QKeySequence("Ctrl+N"), self)
        self._new_snip_shortcut.activated.connect(self.start_screen_snip)

        self._insert_image_shortcut = QShortcut(QKeySequence("Ctrl+I"), self)
        self._insert_image_shortcut.activated.connect(lambda: self.insert_image_from_file())

        self._undo_shortcut = QShortcut(QKeySequence("Ctrl+Z"), self)
        self._undo_shortcut.activated.connect(self.undo_action)

        self._redo_shortcut = QShortcut(QKeySequence("Ctrl+Y"), self)
        self._redo_shortcut.activated.connect(self.redo_action)

        self._delete_shortcut = QShortcut(QKeySequence("Del"), self)
        self._delete_shortcut.activated.connect(self.delete_selected_objects)

        self._escape_shortcut = QShortcut(QKeySequence("Esc"), self)
        self._escape_shortcut.activated.connect(self.canvas_scene.clear_active_interaction)

        self._copy_shortcut = QShortcut(QKeySequence("Ctrl+C"), self)
        self._copy_shortcut.activated.connect(self.copy_blueprint_to_clipboard)

        self._save_shortcut = QShortcut(QKeySequence("Ctrl+S"), self)
        self._save_shortcut.activated.connect(lambda: self.save_blueprint_to_file())

    def _sync_history_buttons(self) -> None:
        self.undo_button.setEnabled(self._document_controller.can_undo)
        self.redo_button.setEnabled(self._document_controller.can_redo)

    def _sync_layer_lane(self) -> None:
        self.layer_lane.set_document(self._document_controller.current_document)

    def set_active_tool(self, tool: CanvasTool) -> None:
        """Switch the active canvas tool across controller, scene, and UI."""
        self._document_controller.set_active_tool(tool)
        self.canvas_scene.set_active_tool(tool)

        button_by_tool = {
            CanvasTool.MOVE: self.move_tool_button,
            CanvasTool.AREA_SELECT: self.area_selection_tool_button,
            CanvasTool.DRAW: self.draw_tool_button,
            CanvasTool.TEXT: self.text_tool_button,
        }
        target_button = button_by_tool[tool]
        if not target_button.isChecked():
            target_button.setChecked(True)

    def set_stroke_color(self, color: StrokeColor) -> None:
        """Switch the active drawing/text color across controller, scene, and swatch picker."""
        self._document_controller.set_active_color(color)
        self.canvas_scene.set_active_color(color)
        if self.color_swatch_picker.active_color != color:
            self.color_swatch_picker.set_color(color)

    def set_font_family(self, font: FontFamily) -> None:
        """Switch the active text font family across controller, scene, and toolbar."""
        self._document_controller.set_active_font(font)
        self.canvas_scene.set_active_font(font)

        idx = self.font_combo_box.findText(font.value)
        if idx >= 0 and self.font_combo_box.currentIndex() != idx:
            self.font_combo_box.setCurrentIndex(idx)

    def _on_font_combo_text_changed(self, text: str) -> None:
        for font_family in FontFamily:
            if font_family.value == text:
                self.set_font_family(font_family)
                return

    def undo_action(self) -> bool:
        """Undo the last annotation action and refresh the canvas scene."""
        if self.canvas_scene.draft_text_item is not None:
            self.canvas_scene.draft_text_item.cancel()

        doc = self._document_controller.undo()
        self._sync_history_buttons()
        if doc is None:
            return False

        self.canvas_scene.set_document(doc)
        self._sync_layer_lane()
        self.statusBar().showMessage("Undid last action.", 2500)
        return True

    def redo_action(self) -> bool:
        """Redo the most recently undone annotation action and refresh the canvas scene."""
        if self.canvas_scene.draft_text_item is not None:
            self.canvas_scene.draft_text_item.cancel()

        doc = self._document_controller.redo()
        self._sync_history_buttons()
        if doc is None:
            return False

        self.canvas_scene.set_document(doc)
        self._sync_layer_lane()
        self.statusBar().showMessage("Redid action.", 2500)
        return True

    def delete_selected_objects(self) -> int:
        """Delete currently selected stroke or text objects from the document and scene."""
        if not self._document_controller.has_document:
            return 0
        if self.canvas_scene.draft_text_item is not None:
            return 0

        selected_ids = self.canvas_scene.selected_object_ids()
        if not selected_ids:
            self.statusBar().showMessage(
                "Use the Move tool to select an object to delete.",
                3000,
            )
            return 0

        updated_doc: CanvasDocument | None = None
        for obj_id in selected_ids:
            updated_doc = self._document_controller.remove_object(obj_id)

        if updated_doc is not None:
            self.canvas_scene.set_document(updated_doc)

        self._sync_history_buttons()
        self._sync_layer_lane()
        self.statusBar().showMessage(f"Deleted {len(selected_ids)} object(s).", 2500)
        return len(selected_ids)

    def copy_blueprint_to_clipboard(self) -> bool:
        """Flatten the active blueprint canvas and copy it onto the system clipboard."""
        if not self._document_controller.has_document or not self.canvas_scene.has_base_image:
            self.statusBar().showMessage("Capture a screen crop before copying.", 3000)
            return False

        flattened = self.canvas_scene.render_flattened_image()
        self._clipboard_port.copy_image(flattened)
        self.statusBar().showMessage("Copied blueprint to clipboard.", 3000)
        return True

    def save_blueprint_to_file(self, target_path: Path | None = None) -> Path | None:
        """Flatten the active blueprint canvas and save it as a PNG or JPEG file."""
        if not self._document_controller.has_document or not self.canvas_scene.has_base_image:
            self.statusBar().showMessage("Capture a screen crop before saving.", 3000)
            return None

        resolved_path = target_path
        if resolved_path is None:
            selected_file, _ = QFileDialog.getSaveFileName(
                self,
                "Save Blueprint",
                "blueprint.png",
                "PNG Image (*.png);;JPEG Image (*.jpg *.jpeg)",
            )
            if not selected_file:
                return None
            resolved_path = Path(selected_file)

        flattened = self.canvas_scene.render_flattened_image()
        self._image_exporter.save_image(flattened, resolved_path)
        self.statusBar().showMessage(f"Saved blueprint to {resolved_path.name}", 4000)
        return resolved_path

    def insert_image_from_file(self, file_path: Path | None = None) -> bool:
        """Open a flat raster image from disk as a new top layer (or Base Image if canvas empty)."""
        target_path = file_path
        if target_path is None:
            selected_file, _ = QFileDialog.getOpenFileName(
                self,
                "Insert Image",
                "",
                IMAGE_FILE_DIALOG_FILTER,
            )
            if not selected_file:
                return False
            target_path = Path(selected_file)

        try:
            loaded_image = self._image_loader.load_image(target_path)
        except (OSError, ValueError) as exc:
            self.statusBar().showMessage(str(exc), 4500)
            return False

        doc = self._document_controller.current_document
        if doc is None:
            self._on_snip_captured(loaded_image)
            self.statusBar().showMessage(
                f"Opened '{target_path.name}' as Base Image "
                f"({loaded_image.width} x {loaded_image.height} px)",
                3500,
            )
            return True

        canvas_w = max(1, round(doc.base_image.width / doc.base_image.device_pixel_ratio))
        canvas_h = max(1, round(doc.base_image.height / doc.base_image.device_pixel_ratio))
        if loaded_image.width > canvas_w or loaded_image.height > canvas_h:
            fitted = fit_image_within_bounds(
                loaded_image,
                max(1, round(canvas_w * 0.8)),
                max(1, round(canvas_h * 0.8)),
            )
        else:
            fitted = loaded_image

        pos_x = max(0.0, (canvas_w - fitted.width) / 2.0)
        pos_y = max(0.0, (canvas_h - fitted.height) / 2.0)
        layer_name = target_path.stem.strip() or target_path.name

        new_layer, image_obj = self._document_controller.add_image_layer(
            image=fitted,
            position=Point(pos_x, pos_y),
            layer_name=layer_name,
        )
        self.canvas_scene.add_image_item(image_obj)
        self.set_active_tool(CanvasTool.MOVE)
        self.canvas_scene.select_object(image_obj.id)
        self._sync_history_buttons()
        self._sync_layer_lane()
        self.statusBar().showMessage(
            f"Inserted layer '{new_layer.name}' ({fitted.width} x {fitted.height} px)",
            3500,
        )
        return True

    def start_screen_snip(self) -> None:
        """Completely hide the main window, freeze the screen, and launch the SnipOverlay."""
        self.setWindowOpacity(0.0)
        self.showMinimized()
        self.hide()
        QApplication.processEvents()

        frozen_screen = self._screen_capturer.capture_full_screen()
        overlay = SnipOverlay(frozen_screen)
        overlay.snip_captured.connect(self._on_snip_captured)
        overlay.snip_cancelled.connect(self._on_snip_cancelled)
        self._active_overlay = overlay
        overlay.show()
        overlay.raise_()
        overlay.activateWindow()

    def _on_snip_captured(self, base_image: BaseImage) -> None:
        self._active_overlay = None
        document = self._document_controller.start_new_document(base_image)
        self.canvas_scene.set_document(document)
        self._central_stack.setCurrentWidget(self._canvas_container)
        self._sync_history_buttons()
        self._sync_layer_lane()

        self._adapt_window_to_image(base_image)
        self._restore_window()
        self.canvas_view.fit_canvas_to_viewport()
        self.statusBar().showMessage(
            f"Captured crop: {base_image.width} x {base_image.height} px",
            4000,
        )

    def _adapt_window_to_image(self, base_image: BaseImage) -> None:
        """Resize the main window to fit the captured crop cleanly within available screen space."""
        logical_w = round(base_image.width / base_image.device_pixel_ratio)
        logical_h = round(base_image.height / base_image.device_pixel_ratio)

        toolbar_h = self._toolbar.sizeHint().height() if self._toolbar is not None else 44
        status_h = max(self.statusBar().sizeHint().height(), 24)
        chrome_w = 24 + LAYER_LANE_WIDTH_PX
        chrome_h = toolbar_h + status_h + 24

        desired_w = max(self.minimumWidth(), logical_w + chrome_w)
        desired_h = max(self.minimumHeight(), logical_h + chrome_h)

        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            max_w = max(self.minimumWidth(), int(avail.width() * 0.92))
            max_h = max(self.minimumHeight(), int(avail.height() * 0.90))
            target_w = min(desired_w, max_w)
            target_h = min(desired_h, max_h)
            self.resize(target_w, target_h)

            x = avail.x() + max(0, (avail.width() - target_w) // 2)
            y = avail.y() + max(0, (avail.height() - target_h) // 2)
            self.move(x, y)
        else:
            self.resize(desired_w, desired_h)

    def _on_snip_cancelled(self) -> None:
        self._active_overlay = None
        self._restore_window()
        self.statusBar().showMessage("Screen capture cancelled.", 3000)

    def _on_stroke_completed(self, points: tuple[Point, ...]) -> None:
        if not self._document_controller.has_document:
            return
        stroke = self._document_controller.add_stroke(points)
        self.canvas_scene.add_stroke_item(stroke)
        self._sync_history_buttons()
        self._sync_layer_lane()

    def _on_text_committed(self, text: str, position: Point) -> None:
        if not self._document_controller.has_document:
            return
        text_obj = self._document_controller.add_text(text=text, position=position)
        self.canvas_scene.add_text_item(text_obj)
        self._sync_history_buttons()
        self._sync_layer_lane()

    def _on_object_moved(self, object_id: str, new_position: Point) -> None:
        if not self._document_controller.has_document:
            return
        self._document_controller.move_object(object_id, new_position)
        self._sync_history_buttons()

    def _on_image_resized(
        self,
        object_id: str,
        new_position: Point,
        display_width: float,
        display_height: float,
    ) -> None:
        if not self._document_controller.has_document:
            return
        self._document_controller.resize_image_object(
            object_id,
            new_position,
            display_width,
            display_height,
        )
        self._sync_history_buttons()
        self.statusBar().showMessage(
            f"Resized image ({round(display_width)} x {round(display_height)} px)",
            2500,
        )

    def _on_canvas_object_selected(self, object_id: str) -> None:
        doc = self._document_controller.current_document
        if doc is None:
            return
        for layer in doc.layers:
            if any(obj.id == object_id for obj in layer.objects):
                if layer.id != doc.active_layer_id:
                    self._document_controller.set_active_layer(layer.id)
                    self._sync_layer_lane()
                return

    def _on_layer_via_copy_requested(self, selection_rect: Rect) -> None:
        doc = self._document_controller.current_document
        if doc is None:
            return

        cropped = crop_base_image(doc.base_image, selection_rect)
        position = Point(float(selection_rect.x), float(selection_rect.y))
        new_layer, image_obj = self._document_controller.add_image_layer(
            image=cropped,
            position=position,
        )
        self.canvas_scene.add_image_item(image_obj)
        self._sync_history_buttons()
        self._sync_layer_lane()
        self.statusBar().showMessage(
            f"Created {new_layer.name} via copy "
            f"({selection_rect.width} x {selection_rect.height} px)",
            3500,
        )

    @staticmethod
    def _intersect_image_object(image_obj: ImageObject, selection_rect: Rect) -> Rect | None:
        """Map selection_rect intersected with image_obj into image_obj's source logical coords."""
        obj_x = round(image_obj.position.x)
        obj_y = round(image_obj.position.y)
        disp_w = max(1, round(image_obj.effective_width))
        disp_h = max(1, round(image_obj.effective_height))

        ix0 = max(obj_x, selection_rect.x)
        iy0 = max(obj_y, selection_rect.y)
        ix1 = min(obj_x + disp_w, selection_rect.x + selection_rect.width)
        iy1 = min(obj_y + disp_h, selection_rect.y + selection_rect.height)
        if ix1 <= ix0 or iy1 <= iy0:
            return None

        src_logical_w = max(1.0, image_obj.image.width / image_obj.image.device_pixel_ratio)
        src_logical_h = max(1.0, image_obj.image.height / image_obj.image.device_pixel_ratio)
        scale_x = src_logical_w / disp_w
        scale_y = src_logical_h / disp_h

        local_x = max(0, min(round(src_logical_w) - 1, round((ix0 - obj_x) * scale_x)))
        local_y = max(0, min(round(src_logical_h) - 1, round((iy0 - obj_y) * scale_y)))
        local_w = max(1, min(round(src_logical_w) - local_x, round((ix1 - ix0) * scale_x)))
        local_h = max(1, min(round(src_logical_h) - local_y, round((iy1 - iy0) * scale_y)))
        return Rect(x=local_x, y=local_y, width=local_w, height=local_h)

    def _resolve_image_layer_target(
        self, doc: CanvasDocument, selection_rect: Rect
    ) -> tuple[ImageObject, Rect] | None:
        """Pick the target visible ImageObject layer (active layer first, then topmost visible)."""
        ordered_layers = [
            *(layer for layer in doc.layers if layer.id == doc.active_layer_id),
            *(layer for layer in reversed(doc.layers) if layer.id != doc.active_layer_id),
        ]
        for layer in ordered_layers:
            if not layer.visible or layer.locked:
                continue
            for obj in reversed(layer.objects):
                if isinstance(obj, ImageObject):
                    local_rect = self._intersect_image_object(obj, selection_rect)
                    if local_rect is not None:
                        return obj, local_rect
        return None

    def _on_remove_content_requested(self, selection_rect: Rect) -> None:
        doc = self._document_controller.current_document
        if doc is None:
            return

        image_target = self._resolve_image_layer_target(doc, selection_rect)

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            if image_target is not None:
                target_obj, local_rect = image_target
                updated_img = self._content_remover.remove_content(target_obj.image, local_rect)
                updated_doc = self._document_controller.replace_image_object(
                    target_obj.id, updated_img
                )
            else:
                updated_base = self._content_remover.remove_content(doc.base_image, selection_rect)
                updated_doc = self._document_controller.replace_base_image(updated_base)
        finally:
            QApplication.restoreOverrideCursor()

        self.canvas_scene.set_document(updated_doc)
        self._sync_history_buttons()
        self._sync_layer_lane()
        self.statusBar().showMessage(
            f"Removed content ({selection_rect.width} x {selection_rect.height} px)",
            3500,
        )

    def _on_layer_visibility_toggled(self, layer_id: str) -> None:
        if not self._document_controller.has_document:
            return
        updated_doc = self._document_controller.toggle_layer_visibility(layer_id)
        self.canvas_scene.set_document(updated_doc)
        self._sync_history_buttons()
        self._sync_layer_lane()

    def _on_layer_delete_requested(self, layer_id: str) -> None:
        if not self._document_controller.has_document:
            return
        updated_doc = self._document_controller.remove_layer(layer_id)
        self.canvas_scene.set_document(updated_doc)
        self._sync_history_buttons()
        self._sync_layer_lane()
        self.statusBar().showMessage("Deleted layer.", 2500)

    def _on_layer_selected(self, layer_id: str) -> None:
        if not self._document_controller.has_document:
            return
        updated_doc = self._document_controller.set_active_layer(layer_id)
        self._sync_layer_lane()
        if self.canvas_scene.active_tool == CanvasTool.MOVE:
            for layer in updated_doc.layers:
                if layer.id == layer_id and len(layer.objects) == 1:
                    self.canvas_scene.select_object(layer.objects[0].id)
                    return

    def _restore_window(self) -> None:
        self.setWindowOpacity(1.0)
        self.showNormal()
        self.raise_()
        self.activateWindow()
