"""Interactive QGraphicsPixmapItem representing a movable copied image layer."""

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsPixmapItem,
    QGraphicsSceneMouseEvent,
    QStyleOptionGraphicsItem,
    QWidget,
)

from finecut.domain.models import ImageObject, Point
from finecut.infrastructure.screen_capturer import base_image_to_pixmap


class ImageGraphicsItem(QGraphicsPixmapItem):
    """Movable raster cutout created via 'Layer via copy' from the base screenshot."""

    def __init__(
        self,
        image_obj: ImageObject,
        on_moved: Callable[[str, Point], None] | None = None,
    ) -> None:
        super().__init__(base_image_to_pixmap(image_obj.image))
        self._image_id = image_obj.id
        self._on_moved = on_moved

        self.setPos(image_obj.position.x, image_obj.position.y)
        self.setZValue(float(image_obj.z_index))
        self._is_movable_interactive = False
        self.set_movable_interactive(False)

    @property
    def image_id(self) -> str:
        """Return the domain ID of this copied image layer object."""
        return self._image_id

    def set_movable_interactive(self, enabled: bool) -> None:
        """Enable or disable selection and dragging (active only with the Move tool)."""
        self._is_movable_interactive = enabled
        if not enabled:
            self.setSelected(False)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, enabled)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, enabled)
        if enabled:
            self.setCursor(Qt.CursorShape.SizeAllCursor)
        else:
            self.unsetCursor()
        self.update()

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionGraphicsItem,
        widget: QWidget | None = None,
    ) -> None:
        del option, widget
        painter.drawPixmap(self.offset(), self.pixmap())

        if self.isSelected():
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor("#FFFFFF"), 1.5, Qt.PenStyle.SolidLine))
            painter.drawRect(self.boundingRect())
            painter.setPen(QPen(QColor("#1E88E5"), 1.5, Qt.PenStyle.DashLine))
            painter.drawRect(self.boundingRect())
            painter.restore()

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
        super().mousePressEvent(event)
        if event.button() == Qt.MouseButton.LeftButton:
            self.setSelected(True)

    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if not self._is_movable_interactive:
            event.ignore()
            return
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton and self._on_moved is not None:
            pos = self.pos()
            self._on_moved(self._image_id, Point(float(pos.x()), float(pos.y())))
