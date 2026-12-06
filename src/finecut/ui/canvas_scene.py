"""QGraphicsScene hosting the immutable cropped base image and annotation objects."""

from math import hypot

from PySide6.QtCore import QObject, QPoint, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QKeyEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsPixmapItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSceneContextMenuEvent,
    QGraphicsSceneMouseEvent,
    QMenu,
)

from finecut.domain.models import (
    BaseImage,
    CanvasDocument,
    CanvasTool,
    FontFamily,
    ImageObject,
    Point,
    Rect,
    StrokeColor,
    StrokeObject,
    TextObject,
)
from finecut.infrastructure.screen_capturer import base_image_to_pixmap, pixmap_to_base_image
from finecut.ui.items.image_item import ImageGraphicsItem
from finecut.ui.items.stroke_item import StrokeGraphicsItem, build_painter_path
from finecut.ui.items.text_item import DraftTextGraphicsItem, TextGraphicsItem

BASE_IMAGE_Z_VALUE = -1000.0
PREVIEW_STROKE_Z_VALUE = 10000.0
MIN_STROKE_DRAG_DISTANCE_PX = 2.0
MIN_POINT_SAMPLE_DISTANCE_PX = 3.0
MIN_AREA_SELECTION_SIZE_PX = 4.0


class BlueprintCanvasScene(QGraphicsScene):
    """Interactive graphics scene displaying the base crop and foreground objects."""

    stroke_completed = Signal(object)
    text_committed = Signal(str, object)
    object_moved = Signal(str, object)
    image_resized = Signal(str, object, float, float)
    object_selected = Signal(str)
    layer_via_copy_requested = Signal(object)
    remove_content_requested = Signal(object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._base_pixmap_item: QGraphicsPixmapItem | None = None
        self._active_tool: CanvasTool = CanvasTool.DRAW
        self._active_color: StrokeColor = StrokeColor.RED
        self._active_font: FontFamily = FontFamily.ARIAL
        self._stroke_width: float = 3.0

        self._is_drawing_stroke: bool = False
        self._active_points: list[Point] = []
        self._preview_path_item: QGraphicsPathItem | None = None

        self._is_selecting_area: bool = False
        self._selection_origin: QPointF | None = None
        self._selection_rect: QRectF | None = None
        self._selection_rect_item: QGraphicsRectItem | None = None

        self._stroke_items: dict[str, StrokeGraphicsItem] = {}
        self._text_items: dict[str, TextGraphicsItem] = {}
        self._image_items: dict[str, ImageGraphicsItem] = {}
        self._draft_text_item: DraftTextGraphicsItem | None = None

    @property
    def has_base_image(self) -> bool:
        """Return True if a base image pixmap is currently loaded in the scene."""
        return self._base_pixmap_item is not None

    @property
    def base_pixmap_item(self) -> QGraphicsPixmapItem | None:
        """Return the background QGraphicsPixmapItem if loaded."""
        return self._base_pixmap_item

    @property
    def active_tool(self) -> CanvasTool:
        """Return the active interaction tool (Draw or Text)."""
        return self._active_tool

    def set_active_tool(self, tool: CanvasTool) -> None:
        """Switch the active interaction tool and sync item movability/selection."""
        if self._draft_text_item is not None and tool != CanvasTool.TEXT:
            self._draft_text_item.commit_or_cancel()
        if tool != CanvasTool.AREA_SELECT:
            self.clear_area_selection()
        if tool != CanvasTool.MOVE:
            self.clearSelection()
        self._active_tool = tool
        self._sync_item_movability()

    @property
    def active_color(self) -> StrokeColor:
        """Return the active drawing/annotation color."""
        return self._active_color

    def set_active_color(self, color: StrokeColor) -> None:
        """Set the active drawing/annotation color (Red, Blue, or Black)."""
        self._active_color = color
        if self._draft_text_item is not None:
            self._draft_text_item.set_text_color(color)

    @property
    def active_font(self) -> FontFamily:
        """Return the active text annotation font family."""
        return self._active_font

    def set_active_font(self, font: FontFamily) -> None:
        """Set the active text annotation font family."""
        self._active_font = font
        if self._draft_text_item is not None:
            self._draft_text_item.set_font_family(font)

    @property
    def stroke_items(self) -> dict[str, StrokeGraphicsItem]:
        """Return a mapping of stroke IDs to their StrokeGraphicsItem instances."""
        return dict(self._stroke_items)

    @property
    def text_items(self) -> dict[str, TextGraphicsItem]:
        """Return a mapping of text IDs to their TextGraphicsItem instances."""
        return dict(self._text_items)

    @property
    def image_items(self) -> dict[str, ImageGraphicsItem]:
        """Return a mapping of copied image layer IDs to their ImageGraphicsItem instances."""
        return dict(self._image_items)

    @property
    def selection_rect(self) -> QRectF | None:
        """Return the active rectangular area selection in scene coordinates, if any."""
        return QRectF(self._selection_rect) if self._selection_rect is not None else None

    @property
    def draft_text_item(self) -> DraftTextGraphicsItem | None:
        """Return the currently active inline DraftTextGraphicsItem if typing."""
        return self._draft_text_item

    def set_document(self, document: CanvasDocument) -> None:
        """Load the document's BaseImage and any existing annotation objects onto the scene."""
        self.clear()
        self._stroke_items.clear()
        self._text_items.clear()
        self._image_items.clear()
        self._preview_path_item = None
        self._selection_rect_item = None
        self._selection_origin = None
        self._selection_rect = None
        self._is_selecting_area = False
        self._draft_text_item = None
        self._is_drawing_stroke = False
        self._active_points.clear()

        pixmap = base_image_to_pixmap(document.base_image)
        item = self.addPixmap(pixmap)
        item.setZValue(BASE_IMAGE_Z_VALUE)
        item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, False)
        item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
        self._base_pixmap_item = item

        logical_size = pixmap.deviceIndependentSize()
        self.setSceneRect(0.0, 0.0, logical_size.width(), logical_size.height())

        for obj in document.visible_objects():
            if isinstance(obj, StrokeObject):
                self.add_stroke_item(obj)
            elif isinstance(obj, TextObject):
                self.add_text_item(obj)
            elif isinstance(obj, ImageObject):
                self.add_image_item(obj)

    def add_stroke_item(self, stroke: StrokeObject) -> StrokeGraphicsItem:
        """Create and add a StrokeGraphicsItem to the scene for a domain StrokeObject."""
        stroke_item = StrokeGraphicsItem(stroke, on_moved=self._notify_object_moved)
        stroke_item.set_movable_interactive(self._active_tool == CanvasTool.MOVE)
        self.addItem(stroke_item)
        self._stroke_items[stroke.id] = stroke_item
        return stroke_item

    def add_text_item(self, text_obj: TextObject) -> TextGraphicsItem:
        """Create and add a movable TextGraphicsItem to the scene for a domain TextObject."""
        text_item = TextGraphicsItem(text_obj, on_moved=self._notify_object_moved)
        text_item.set_movable_interactive(self._active_tool == CanvasTool.MOVE)
        self.addItem(text_item)
        self._text_items[text_obj.id] = text_item
        return text_item

    def add_image_item(self, image_obj: ImageObject) -> ImageGraphicsItem:
        """Create and add a movable/resizable ImageGraphicsItem for a domain ImageObject."""
        image_item = ImageGraphicsItem(
            image_obj,
            on_moved=self._notify_object_moved,
            on_resized=self._notify_image_resized,
        )
        image_item.set_movable_interactive(self._active_tool == CanvasTool.MOVE)
        self.addItem(image_item)
        self._image_items[image_obj.id] = image_item
        return image_item

    def _sync_item_movability(self) -> None:
        allow_move = self._active_tool == CanvasTool.MOVE
        for stroke_item in self._stroke_items.values():
            stroke_item.set_movable_interactive(allow_move)
        for text_item in self._text_items.values():
            text_item.set_movable_interactive(allow_move)
        for image_item in self._image_items.values():
            image_item.set_movable_interactive(allow_move)

    def select_object(self, object_id: str) -> None:
        """Exclusively select the scene item matching object_id if present."""
        if object_id in self._image_items:
            self._select_exclusively(self._image_items[object_id])
        elif object_id in self._text_items:
            self._select_exclusively(self._text_items[object_id])
        elif object_id in self._stroke_items:
            self._select_exclusively(self._stroke_items[object_id])

    def deactivate_all_move_modes(self, except_id: str | None = None) -> None:
        """Clear selection on all stroke items except except_id."""
        for stroke_id, item in self._stroke_items.items():
            if stroke_id != except_id:
                item.setSelected(False)

    def selected_object_ids(self) -> tuple[str, ...]:
        """Return the domain IDs of any currently selected canvas objects."""
        selected: list[str] = []
        for stroke_id, stroke_item in self._stroke_items.items():
            if stroke_item.isSelected():
                selected.append(stroke_id)
        for text_id, text_item in self._text_items.items():
            if text_item.isSelected():
                selected.append(text_id)
        for image_id, image_item in self._image_items.items():
            if image_item.isSelected():
                selected.append(image_id)
        return tuple(selected)

    def clear_area_selection(self) -> None:
        """Remove any active rectangular area selection marquee from the scene."""
        if self._selection_rect_item is not None:
            if self._selection_rect_item.scene() is self:
                self.removeItem(self._selection_rect_item)
            self._selection_rect_item = None
        self._is_selecting_area = False
        self._selection_origin = None
        self._selection_rect = None

    def _consume_selection_rect(self) -> Rect | None:
        """Clamp active selection to scene bounds, clear the marquee, and return a domain Rect."""
        if self._selection_rect is None or not self.has_base_image:
            return None

        bounded = self._selection_rect.intersected(self.sceneRect())
        if bounded.width() < 1.0 or bounded.height() < 1.0:
            self.clear_area_selection()
            return None

        scene_w = max(1, round(self.sceneRect().width()))
        scene_h = max(1, round(self.sceneRect().height()))
        x = max(0, min(scene_w - 1, round(bounded.x())))
        y = max(0, min(scene_h - 1, round(bounded.y())))
        width = max(1, min(scene_w - x, round(bounded.width())))
        height = max(1, min(scene_h - y, round(bounded.height())))

        self.clear_area_selection()
        return Rect(x=x, y=y, width=width, height=height)

    def trigger_layer_via_copy(self) -> bool:
        """Emit layer_via_copy_requested for the active selection rectangle and clear marquee."""
        rect = self._consume_selection_rect()
        if rect is None:
            return False
        self.layer_via_copy_requested.emit(rect)
        return True

    def trigger_remove_content(self) -> bool:
        """Emit remove_content_requested for the active selection rectangle and clear marquee."""
        rect = self._consume_selection_rect()
        if rect is None:
            return False
        self.remove_content_requested.emit(rect)
        return True

    def clear_active_interaction(self) -> None:
        """Cancel any draft editor, selection marquee, or preview stroke and clear selection."""
        if self._draft_text_item is not None:
            self._draft_text_item.cancel()
            return
        self.clear_area_selection()
        self._cancel_preview_stroke()
        self.deactivate_all_move_modes()
        self.clearSelection()

    def render_flattened_image(self) -> BaseImage:
        """Flatten the base crop and all visible annotation items into a single BaseImage."""
        if self._base_pixmap_item is None:
            raise RuntimeError("Cannot flatten scene when no base image is loaded.")

        if self._draft_text_item is not None:
            self._draft_text_item.commit_or_cancel()

        self.clear_area_selection()
        self._cancel_preview_stroke()
        self.deactivate_all_move_modes()
        self.clearSelection()

        base_pixmap = self._base_pixmap_item.pixmap()
        output_pixmap = QPixmap(base_pixmap.width(), base_pixmap.height())
        output_pixmap.setDevicePixelRatio(base_pixmap.devicePixelRatio())
        output_pixmap.fill(Qt.GlobalColor.transparent)

        scene_rect = self.sceneRect()
        target_rect = QRectF(0.0, 0.0, scene_rect.width(), scene_rect.height())

        painter = QPainter(output_pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        self.render(painter, target_rect, scene_rect)
        painter.end()

        return pixmap_to_base_image(output_pixmap)

    def _notify_object_moved(self, object_id: str, new_position: Point) -> None:
        self.object_moved.emit(object_id, new_position)

    def _notify_image_resized(
        self,
        object_id: str,
        new_position: Point,
        display_width: float,
        display_height: float,
    ) -> None:
        self.image_resized.emit(object_id, new_position, display_width, display_height)

    def _stroke_item_at(self, scene_pos: QPointF) -> StrokeGraphicsItem | None:
        for item in self.items(scene_pos):
            if isinstance(item, StrokeGraphicsItem):
                return item
        return None

    def _text_item_at(self, scene_pos: QPointF) -> TextGraphicsItem | None:
        for item in self.items(scene_pos):
            if isinstance(item, TextGraphicsItem):
                return item
        return None

    def _draft_item_at(self, scene_pos: QPointF) -> DraftTextGraphicsItem | None:
        for item in self.items(scene_pos):
            if isinstance(item, DraftTextGraphicsItem):
                return item
        return None

    def _image_item_at(self, scene_pos: QPointF) -> ImageGraphicsItem | None:
        for item in self.items(scene_pos):
            if isinstance(item, ImageGraphicsItem):
                return item
        return None

    def _movable_item_at(
        self, scene_pos: QPointF
    ) -> StrokeGraphicsItem | TextGraphicsItem | ImageGraphicsItem | None:
        for item in self.items(scene_pos):
            if isinstance(item, (StrokeGraphicsItem, TextGraphicsItem, ImageGraphicsItem)):
                return item
        return None

    @staticmethod
    def _object_id_for_item(
        item: StrokeGraphicsItem | TextGraphicsItem | ImageGraphicsItem,
    ) -> str:
        if isinstance(item, StrokeGraphicsItem):
            return item.stroke_id
        if isinstance(item, TextGraphicsItem):
            return item.text_id
        return item.image_id

    def _select_exclusively(self, target_item: QGraphicsItem) -> None:
        """Ensure only target_item is selected across the entire scene."""
        for stroke_item in self._stroke_items.values():
            if stroke_item is not target_item:
                stroke_item.setSelected(False)
        for text_item in self._text_items.values():
            if text_item is not target_item:
                text_item.setSelected(False)
        for image_item in self._image_items.values():
            if image_item is not target_item:
                image_item.setSelected(False)
        target_item.setSelected(True)

    def mouseDoubleClickEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.has_base_image:
            self._cancel_preview_stroke()
            scene_pos = event.scenePos()

            if self._draft_text_item is not None and self._draft_item_at(scene_pos) is None:
                self._draft_text_item.commit_or_cancel()

            if self._active_tool == CanvasTool.TEXT:
                if self._draft_item_at(scene_pos) is not None:
                    super().mouseDoubleClickEvent(event)
                    return
                if self._text_item_at(scene_pos) is not None:
                    event.accept()
                    return
                self.clearSelection()
                self._start_draft_text(scene_pos)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            if self._draft_text_item is not None:
                super().keyPressEvent(event)
                return
            self.clear_active_interaction()
            event.accept()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.has_base_image:
            scene_pos = event.scenePos()

            if self._draft_item_at(scene_pos) is not None:
                super().mousePressEvent(event)
                return

            if self._draft_text_item is not None:
                self._draft_text_item.commit_or_cancel()
                self.clearSelection()
                event.accept()
                return

            if self._active_tool == CanvasTool.MOVE:
                hit_item = self._movable_item_at(scene_pos)
                if hit_item is not None:
                    self._select_exclusively(hit_item)
                    self.object_selected.emit(self._object_id_for_item(hit_item))
                    super().mousePressEvent(event)
                    return
                self.clearSelection()
                event.accept()
                return

            self.clearSelection()

            if self._active_tool == CanvasTool.AREA_SELECT:
                self._start_area_selection(scene_pos)
                event.accept()
                return

            if self._active_tool != CanvasTool.DRAW:
                event.accept()
                return

            self._start_preview_stroke(scene_pos)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if self._is_selecting_area and self._selection_origin is not None:
            self._update_area_selection(event.scenePos())
            event.accept()
            return
        if self._is_drawing_stroke and self._preview_path_item is not None:
            pos = event.scenePos()
            candidate = Point(float(pos.x()), float(pos.y()))
            if not self._active_points or (
                hypot(
                    candidate.x - self._active_points[-1].x,
                    candidate.y - self._active_points[-1].y,
                )
                >= MIN_POINT_SAMPLE_DISTANCE_PX
            ):
                self._active_points.append(candidate)
                self._preview_path_item.setPath(build_painter_path(tuple(self._active_points)))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._is_selecting_area:
            self._update_area_selection(event.scenePos())
            rect = self._selection_rect
            self._is_selecting_area = False
            self._selection_origin = None

            if (
                rect is None
                or rect.width() < MIN_AREA_SELECTION_SIZE_PX
                or rect.height() < MIN_AREA_SELECTION_SIZE_PX
            ):
                self.clear_area_selection()
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton and self._is_drawing_stroke:
            pos = event.scenePos()
            end_pt = Point(float(pos.x()), float(pos.y()))
            if not self._active_points or self._active_points[-1] != end_pt:
                self._active_points.append(end_pt)

            points = tuple(self._active_points)
            self._cancel_preview_stroke()

            if self._has_minimum_drag_distance(points):
                self.stroke_completed.emit(points)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def build_selection_context_menu(self) -> QMenu:
        """Build the context menu shown when right-clicking inside an active area selection."""
        menu = QMenu()
        layer_via_copy_action = menu.addAction("Layer via copy")
        layer_via_copy_action.triggered.connect(lambda checked=False: self.trigger_layer_via_copy())
        remove_content_action = menu.addAction("Remove Content")
        remove_content_action.triggered.connect(lambda checked=False: self.trigger_remove_content())
        return menu

    @staticmethod
    def _exec_context_menu(menu: QMenu, screen_pos: QPoint) -> None:
        menu.exec(screen_pos)

    def contextMenuEvent(self, event: QGraphicsSceneContextMenuEvent) -> None:
        if (
            self._active_tool == CanvasTool.AREA_SELECT
            and self._selection_rect is not None
            and self._selection_rect.contains(event.scenePos())
        ):
            menu = self.build_selection_context_menu()
            self._exec_context_menu(menu, event.screenPos())
            event.accept()
            return
        super().contextMenuEvent(event)

    def _start_draft_text(self, scene_pos: QPointF) -> None:
        position = Point(float(scene_pos.x()), float(scene_pos.y()))
        draft = DraftTextGraphicsItem(
            position=position,
            font_family=self._active_font,
            color=self._active_color,
            on_committed=self._on_draft_text_committed,
            on_cancelled=self._on_draft_text_cancelled,
        )
        self.addItem(draft)
        self._draft_text_item = draft
        self.setFocusItem(draft)
        draft.setFocus()

    def _on_draft_text_committed(self, text: str, position: Point) -> None:
        self._remove_draft_text_item()
        self.text_committed.emit(text, position)

    def _on_draft_text_cancelled(self) -> None:
        self._remove_draft_text_item()

    def _remove_draft_text_item(self) -> None:
        if self._draft_text_item is not None:
            item = self._draft_text_item
            self._draft_text_item = None
            if item.scene() is self:
                self.removeItem(item)

    def _clamp_to_scene(self, scene_pos: QPointF) -> QPointF:
        bounds = self.sceneRect()
        clamped_x = max(bounds.left(), min(bounds.right(), float(scene_pos.x())))
        clamped_y = max(bounds.top(), min(bounds.bottom(), float(scene_pos.y())))
        return QPointF(clamped_x, clamped_y)

    def _start_area_selection(self, scene_pos: QPointF) -> None:
        self.clear_area_selection()
        origin = self._clamp_to_scene(scene_pos)
        self._is_selecting_area = True
        self._selection_origin = origin
        self._selection_rect = QRectF(origin, origin)

        marquee = QGraphicsRectItem(self._selection_rect)
        marquee.setPen(QPen(QColor("#1E88E5"), 1.5, Qt.PenStyle.DashLine))
        marquee.setBrush(QBrush(QColor(59, 130, 246, 40)))
        marquee.setZValue(PREVIEW_STROKE_Z_VALUE)
        self.addItem(marquee)
        self._selection_rect_item = marquee

    def _update_area_selection(self, scene_pos: QPointF) -> None:
        if self._selection_origin is None or self._selection_rect_item is None:
            return
        clamped = self._clamp_to_scene(scene_pos)
        rect = QRectF(self._selection_origin, clamped).normalized()
        self._selection_rect = rect
        self._selection_rect_item.setRect(rect)

    def _start_preview_stroke(self, scene_pos: QPointF) -> None:
        self._is_drawing_stroke = True
        start_pt = Point(float(scene_pos.x()), float(scene_pos.y()))
        self._active_points = [start_pt]

        preview = QGraphicsPathItem()
        pen = QPen(
            QColor(self._active_color.value),
            self._stroke_width,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        preview.setPen(pen)
        preview.setZValue(PREVIEW_STROKE_Z_VALUE)
        preview.setPath(build_painter_path(tuple(self._active_points)))
        self.addItem(preview)
        self._preview_path_item = preview

    def _cancel_preview_stroke(self) -> None:
        if self._preview_path_item is not None:
            self.removeItem(self._preview_path_item)
            self._preview_path_item = None
        self._is_drawing_stroke = False
        self._active_points.clear()

    @staticmethod
    def _has_minimum_drag_distance(points: tuple[Point, ...]) -> bool:
        if len(points) < 2:
            return False
        origin = points[0]
        return any(
            hypot(pt.x - origin.x, pt.y - origin.y) >= MIN_STROKE_DRAG_DISTANCE_PX
            for pt in points[1:]
        )
