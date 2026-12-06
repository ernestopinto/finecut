"""Interactive QGraphicsPixmapItem representing a movable and resizable image layer."""

from collections.abc import Callable
from enum import StrEnum

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsPixmapItem,
    QGraphicsSceneHoverEvent,
    QGraphicsSceneMouseEvent,
    QStyleOptionGraphicsItem,
    QWidget,
)

from finecut.domain.models import ImageObject, Point
from finecut.infrastructure.screen_capturer import base_image_to_pixmap

MIN_IMAGE_SIZE_PX = 16.0
HANDLE_VISUAL_SIZE_PX = 8.0
HANDLE_HIT_SIZE_PX = 12.0
BOUNDING_MARGIN_PX = HANDLE_HIT_SIZE_PX / 2.0 + 2.0


class _ResizeHandle(StrEnum):
    TOP_LEFT = "top_left"
    TOP = "top"
    TOP_RIGHT = "top_right"
    RIGHT = "right"
    BOTTOM_RIGHT = "bottom_right"
    BOTTOM = "bottom"
    BOTTOM_LEFT = "bottom_left"
    LEFT = "left"


_CORNER_HANDLES: frozenset[_ResizeHandle] = frozenset(
    {
        _ResizeHandle.TOP_LEFT,
        _ResizeHandle.TOP_RIGHT,
        _ResizeHandle.BOTTOM_RIGHT,
        _ResizeHandle.BOTTOM_LEFT,
    }
)

_HANDLE_CURSORS: dict[_ResizeHandle, Qt.CursorShape] = {
    _ResizeHandle.TOP_LEFT: Qt.CursorShape.SizeFDiagCursor,
    _ResizeHandle.BOTTOM_RIGHT: Qt.CursorShape.SizeFDiagCursor,
    _ResizeHandle.TOP_RIGHT: Qt.CursorShape.SizeBDiagCursor,
    _ResizeHandle.BOTTOM_LEFT: Qt.CursorShape.SizeBDiagCursor,
    _ResizeHandle.TOP: Qt.CursorShape.SizeVerCursor,
    _ResizeHandle.BOTTOM: Qt.CursorShape.SizeVerCursor,
    _ResizeHandle.LEFT: Qt.CursorShape.SizeHorCursor,
    _ResizeHandle.RIGHT: Qt.CursorShape.SizeHorCursor,
}


class ImageGraphicsItem(QGraphicsPixmapItem):
    """Movable and resizable raster image layer object (inserted or copied)."""

    def __init__(
        self,
        image_obj: ImageObject,
        on_moved: Callable[[str, Point], None] | None = None,
        on_resized: Callable[[str, Point, float, float], None] | None = None,
    ) -> None:
        super().__init__(base_image_to_pixmap(image_obj.image))
        self._image_id = image_obj.id
        self._on_moved = on_moved
        self._on_resized = on_resized
        self._display_width = float(image_obj.effective_width)
        self._display_height = float(image_obj.effective_height)

        self._active_handle: _ResizeHandle | None = None
        self._resize_start_scene_rect: QRectF | None = None
        self._resize_aspect_ratio: float = 1.0

        self.setPos(image_obj.position.x, image_obj.position.y)
        self.setZValue(float(image_obj.z_index))
        self._is_movable_interactive = False
        self.set_movable_interactive(False)

    @property
    def image_id(self) -> str:
        """Return the domain ID of this image layer object."""
        return self._image_id

    @property
    def display_width(self) -> float:
        """Return the current rendered logical width in scene pixels."""
        return self._display_width

    @property
    def display_height(self) -> float:
        """Return the current rendered logical height in scene pixels."""
        return self._display_height

    def image_rect(self) -> QRectF:
        """Return the local rectangle occupied by the rendered image."""
        return QRectF(0.0, 0.0, self._display_width, self._display_height)

    def set_movable_interactive(self, enabled: bool) -> None:
        """Enable or disable selection, dragging, and resize handles (active in Move tool)."""
        self._is_movable_interactive = enabled
        self._active_handle = None
        self._resize_start_scene_rect = None
        if not enabled:
            self.setSelected(False)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, enabled)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, enabled)
        self.setAcceptHoverEvents(enabled)
        if enabled:
            self.setCursor(Qt.CursorShape.SizeAllCursor)
        else:
            self.unsetCursor()
        self.update()

    def boundingRect(self) -> QRectF:
        """Include handle margin so Qt repaints selection outline and handles with no trails."""
        return self.image_rect().adjusted(
            -BOUNDING_MARGIN_PX,
            -BOUNDING_MARGIN_PX,
            BOUNDING_MARGIN_PX,
            BOUNDING_MARGIN_PX,
        )

    def shape(self) -> QPainterPath:
        """Include resize handle hit zones when selected so corner/edge clicks always hit."""
        path = QPainterPath()
        # WindingFill ensures overlapping handle rects union cleanly instead of punching holes.
        path.setFillRule(Qt.FillRule.WindingFill)
        path.addRect(self.image_rect())
        if self._is_movable_interactive and self.isSelected():
            half_hit = HANDLE_HIT_SIZE_PX / 2.0
            for center in self._handle_centers().values():
                path.addRect(
                    QRectF(
                        center.x() - half_hit,
                        center.y() - half_hit,
                        HANDLE_HIT_SIZE_PX,
                        HANDLE_HIT_SIZE_PX,
                    )
                )
        return path

    def _handle_centers(self) -> dict[_ResizeHandle, QPointF]:
        rect = self.image_rect()
        mid_x = rect.center().x()
        mid_y = rect.center().y()
        return {
            _ResizeHandle.TOP_LEFT: QPointF(rect.left(), rect.top()),
            _ResizeHandle.TOP: QPointF(mid_x, rect.top()),
            _ResizeHandle.TOP_RIGHT: QPointF(rect.right(), rect.top()),
            _ResizeHandle.RIGHT: QPointF(rect.right(), mid_y),
            _ResizeHandle.BOTTOM_RIGHT: QPointF(rect.right(), rect.bottom()),
            _ResizeHandle.BOTTOM: QPointF(mid_x, rect.bottom()),
            _ResizeHandle.BOTTOM_LEFT: QPointF(rect.left(), rect.bottom()),
            _ResizeHandle.LEFT: QPointF(rect.left(), mid_y),
        }

    def _handle_at(self, local_pos: QPointF) -> _ResizeHandle | None:
        half_hit = HANDLE_HIT_SIZE_PX / 2.0
        for handle, center in self._handle_centers().items():
            hit_rect = QRectF(
                center.x() - half_hit,
                center.y() - half_hit,
                HANDLE_HIT_SIZE_PX,
                HANDLE_HIT_SIZE_PX,
            )
            if hit_rect.contains(local_pos):
                return handle
        return None

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionGraphicsItem,
        widget: QWidget | None = None,
    ) -> None:
        del option, widget
        pixmap = self.pixmap()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.drawPixmap(self.image_rect(), pixmap, QRectF(pixmap.rect()))

        if self.isSelected():
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            border_rect = self.image_rect()
            painter.setPen(QPen(QColor("#FFFFFF"), 1.5, Qt.PenStyle.SolidLine))
            painter.drawRect(border_rect)
            painter.setPen(QPen(QColor("#1E88E5"), 1.5, Qt.PenStyle.DashLine))
            painter.drawRect(border_rect)

            half_vis = HANDLE_VISUAL_SIZE_PX / 2.0
            painter.setBrush(QBrush(QColor("#FFFFFF")))
            painter.setPen(QPen(QColor("#1E88E5"), 1.5, Qt.PenStyle.SolidLine))
            for center in self._handle_centers().values():
                painter.drawRect(
                    QRectF(
                        center.x() - half_vis,
                        center.y() - half_vis,
                        HANDLE_VISUAL_SIZE_PX,
                        HANDLE_VISUAL_SIZE_PX,
                    )
                )
        painter.restore()

    def hoverMoveEvent(self, event: QGraphicsSceneHoverEvent) -> None:
        if self._is_movable_interactive and self.isSelected():
            handle = self._handle_at(event.pos())
            if handle is not None:
                self.setCursor(_HANDLE_CURSORS[handle])
            else:
                self.setCursor(Qt.CursorShape.SizeAllCursor)
        super().hoverMoveEvent(event)

    def mousePressEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if not self._is_movable_interactive:
            event.ignore()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            scene = self.scene()
            if scene is not None:
                for item in scene.selectedItems():
                    if item is not self:
                        item.setSelected(False)

            if self.isSelected():
                handle = self._handle_at(event.pos())
                if handle is not None:
                    self._active_handle = handle
                    self._resize_start_scene_rect = QRectF(
                        self.pos().x(),
                        self.pos().y(),
                        self._display_width,
                        self._display_height,
                    )
                    self._resize_aspect_ratio = self._display_width / max(
                        1.0, self._display_height
                    )
                    self.setCursor(_HANDLE_CURSORS[handle])
                    event.accept()
                    return

        super().mousePressEvent(event)
        if event.button() == Qt.MouseButton.LeftButton:
            self.setSelected(True)

    def mouseMoveEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if self._active_handle is not None and self._resize_start_scene_rect is not None:
            preserve_aspect = not bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            self._apply_resize(event.scenePos(), preserve_aspect=preserve_aspect)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if not self._is_movable_interactive:
            event.ignore()
            return
        if self._active_handle is not None:
            self._active_handle = None
            self._resize_start_scene_rect = None
            self.setCursor(Qt.CursorShape.SizeAllCursor)
            if self._on_resized is not None:
                pos = self.pos()
                self._on_resized(
                    self._image_id,
                    Point(float(pos.x()), float(pos.y())),
                    float(self._display_width),
                    float(self._display_height),
                )
            event.accept()
            return

        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton and self._on_moved is not None:
            pos = self.pos()
            self._on_moved(self._image_id, Point(float(pos.x()), float(pos.y())))

    def _apply_resize(self, scene_pos: QPointF, *, preserve_aspect: bool) -> None:
        handle = self._active_handle
        start = self._resize_start_scene_rect
        if handle is None or start is None:
            return

        new_x = start.left()
        new_y = start.top()
        new_w = start.width()
        new_h = start.height()

        if handle in _CORNER_HANDLES:
            is_left = handle in (_ResizeHandle.TOP_LEFT, _ResizeHandle.BOTTOM_LEFT)
            is_top = handle in (_ResizeHandle.TOP_LEFT, _ResizeHandle.TOP_RIGHT)
            anchor_x = start.right() if is_left else start.left()
            anchor_y = start.bottom() if is_top else start.top()

            raw_w = max(
                MIN_IMAGE_SIZE_PX,
                (anchor_x - scene_pos.x()) if is_left else (scene_pos.x() - anchor_x),
            )
            raw_h = max(
                MIN_IMAGE_SIZE_PX,
                (anchor_y - scene_pos.y()) if is_top else (scene_pos.y() - anchor_y),
            )

            if preserve_aspect:
                ratio = self._resize_aspect_ratio
                if raw_w / ratio >= raw_h:
                    new_w = raw_w
                    new_h = new_w / ratio
                else:
                    new_h = raw_h
                    new_w = new_h * ratio
                min_scale = max(
                    1.0,
                    MIN_IMAGE_SIZE_PX / max(new_w, 1e-6),
                    MIN_IMAGE_SIZE_PX / max(new_h, 1e-6),
                )
                new_w *= min_scale
                new_h *= min_scale
            else:
                new_w = raw_w
                new_h = raw_h

            new_x = (anchor_x - new_w) if is_left else anchor_x
            new_y = (anchor_y - new_h) if is_top else anchor_y
        elif handle == _ResizeHandle.LEFT:
            anchor_x = start.right()
            new_w = max(MIN_IMAGE_SIZE_PX, anchor_x - scene_pos.x())
            new_x = anchor_x - new_w
        elif handle == _ResizeHandle.RIGHT:
            new_w = max(MIN_IMAGE_SIZE_PX, scene_pos.x() - start.left())
        elif handle == _ResizeHandle.TOP:
            anchor_y = start.bottom()
            new_h = max(MIN_IMAGE_SIZE_PX, anchor_y - scene_pos.y())
            new_y = anchor_y - new_h
        elif handle == _ResizeHandle.BOTTOM:
            new_h = max(MIN_IMAGE_SIZE_PX, scene_pos.y() - start.top())

        self.prepareGeometryChange()
        self._display_width = float(new_w)
        self._display_height = float(new_h)
        self.setPos(float(new_x), float(new_y))
        self.update()
