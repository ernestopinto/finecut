"""Right-side Layer Lane displaying stacked layers from Layer N down to Layer 0 - bck."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from finecut.domain.models import CanvasDocument, ImageObject, Layer, StrokeObject, TextObject
from finecut.infrastructure.screen_capturer import base_image_to_pixmap
from finecut.ui.toolbar_icons import (
    create_delete_icon,
    create_eye_closed_icon,
    create_eye_open_icon,
)

BASE_LAYER_KEY = "__base__"
LAYER_LANE_WIDTH_PX = 212
_THUMB_WIDTH_PX = 88
_THUMB_HEIGHT_PX = 48

_ACTION_BUTTON_STYLE = """
QPushButton {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 4px;
}
QPushButton:hover {
    background-color: #E5E7EB;
    border: 1px solid #D1D5DB;
}
"""

_CARD_ACTIVE_STYLE = """
QFrame#LayerCard {
    background-color: #EFF6FF;
    border: 1.5px solid #3B82F6;
    border-radius: 6px;
}
"""

_CARD_IDLE_STYLE = """
QFrame#LayerCard {
    background-color: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 6px;
}
QFrame#LayerCard:hover {
    border: 1px solid #CBD5E1;
}
"""


def _build_checkerboard_thumbnail(
    width: int = _THUMB_WIDTH_PX, height: int = _THUMB_HEIGHT_PX
) -> QPixmap:
    pixmap = QPixmap(width, height)
    pixmap.fill(QColor("#FFFFFF"))
    painter = QPainter(pixmap)
    tile = 6
    light = QColor("#F3F4F6")
    for y in range(0, height, tile):
        for x in range(0, width, tile):
            if ((x // tile) + (y // tile)) % 2 == 1:
                painter.fillRect(x, y, tile, tile, light)
    painter.end()
    return pixmap


def _render_pixmap_thumbnail(source: QPixmap) -> QPixmap:
    thumb = _build_checkerboard_thumbnail()
    if source.isNull():
        return thumb

    scaled = source.scaled(
        _THUMB_WIDTH_PX - 4,
        _THUMB_HEIGHT_PX - 4,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    painter = QPainter(thumb)
    x = (_THUMB_WIDTH_PX - scaled.width()) // 2
    y = (_THUMB_HEIGHT_PX - scaled.height()) // 2
    painter.drawPixmap(x, y, scaled)
    painter.end()
    return thumb


def _render_layer_thumbnail(layer: Layer) -> QPixmap:
    for obj in reversed(layer.objects):
        if isinstance(obj, ImageObject):
            return _render_pixmap_thumbnail(base_image_to_pixmap(obj.image))

    thumb = _build_checkerboard_thumbnail()
    if not layer.objects:
        return thumb

    has_stroke = any(isinstance(obj, StrokeObject) for obj in layer.objects)
    has_text = any(isinstance(obj, TextObject) for obj in layer.objects)
    badge = "Draw / Text" if has_stroke and has_text else ("Draw" if has_stroke else "Text")

    painter = QPainter(thumb)
    painter.setPen(QColor("#4B5563"))
    painter.drawText(thumb.rect(), Qt.AlignmentFlag.AlignCenter, badge)
    painter.end()
    return thumb


class LayerCardWidget(QFrame):
    """Single row card in the Layer Lane with thumbnail, name, eye toggle, and optional delete."""

    visibility_toggled = Signal()
    delete_requested = Signal()
    card_clicked = Signal()

    def __init__(
        self,
        layer_key: str,
        title: str,
        thumbnail: QPixmap,
        *,
        is_visible: bool,
        is_active: bool,
        allow_delete: bool,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("LayerCard")
        self._layer_key = layer_key
        self._is_visible = is_visible
        self.setStyleSheet(_CARD_ACTIVE_STYLE if is_active else _CARD_IDLE_STYLE)

        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(6, 6, 6, 6)
        root_layout.setSpacing(6)

        preview_col = QVBoxLayout()
        preview_col.setContentsMargins(0, 0, 0, 0)
        preview_col.setSpacing(3)

        self.thumbnail_label = QLabel(self)
        self.thumbnail_label.setFixedSize(QSize(_THUMB_WIDTH_PX, _THUMB_HEIGHT_PX))
        self.thumbnail_label.setPixmap(thumbnail)
        self.thumbnail_label.setStyleSheet("border: 1px solid #D1D5DB; border-radius: 3px;")
        preview_col.addWidget(self.thumbnail_label)

        self.title_label = QLabel(title, self)
        title_color = "#1F2937" if is_visible else "#9CA3AF"
        self.title_label.setStyleSheet(f"color: {title_color}; font-size: 11px; font-weight: 600;")
        preview_col.addWidget(self.title_label)

        root_layout.addLayout(preview_col, 1)

        actions_col = QVBoxLayout()
        actions_col.setContentsMargins(0, 0, 0, 0)
        actions_col.setSpacing(4)
        actions_col.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)

        self.visibility_button = QPushButton(self)
        self.visibility_button.setIcon(
            create_eye_open_icon() if is_visible else create_eye_closed_icon()
        )
        self.visibility_button.setIconSize(QSize(16, 16))
        self.visibility_button.setFixedSize(QSize(26, 26))
        self.visibility_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.visibility_button.setStyleSheet(_ACTION_BUTTON_STYLE)
        self.visibility_button.setAccessibleName(f"Toggle visibility for {title}")
        self.visibility_button.setToolTip("Hide layer" if is_visible else "Show layer")
        self.visibility_button.clicked.connect(lambda checked=False: self.visibility_toggled.emit())
        actions_col.addWidget(self.visibility_button)

        self.delete_button: QPushButton | None = None
        if allow_delete:
            delete_btn = QPushButton(self)
            delete_btn.setIcon(create_delete_icon())
            delete_btn.setIconSize(QSize(16, 16))
            delete_btn.setFixedSize(QSize(26, 26))
            delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            delete_btn.setStyleSheet(_ACTION_BUTTON_STYLE)
            delete_btn.setAccessibleName(f"Delete {title}")
            delete_btn.setToolTip(f"Delete {title}")
            delete_btn.clicked.connect(lambda checked=False: self.delete_requested.emit())
            actions_col.addWidget(delete_btn)
            self.delete_button = delete_btn

        root_layout.addLayout(actions_col)

    @property
    def layer_key(self) -> str:
        """Return the identifier key for this layer card ('__base__' or Layer.id)."""
        return self._layer_key

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.card_clicked.emit()
        super().mousePressEvent(event)


class LayerLaneWidget(QWidget):
    """Right-side lane displaying stacked layers from Layer N at top to Layer 0 - bck at bottom."""

    base_visibility_toggled = Signal()
    layer_visibility_toggled = Signal(str)
    layer_delete_requested = Signal(str)
    layer_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedWidth(LAYER_LANE_WIDTH_PX)
        self.setStyleSheet("LayerLaneWidget { background-color: #F9FAFB; }")

        self._layer_cards: dict[str, LayerCardWidget] = {}
        self._ordered_keys: tuple[str, ...] = ()

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        frame = QFrame(self)
        frame.setStyleSheet("QFrame { background-color: #F9FAFB; border-left: 1px solid #E5E7EB; }")
        frame_layout = QVBoxLayout(frame)
        frame_layout.setContentsMargins(8, 8, 8, 8)
        frame_layout.setSpacing(6)

        header = QLabel("Layers", frame)
        header.setStyleSheet(
            "color: #374151; font-size: 12px; font-weight: 700; border: none; padding-left: 2px;"
        )
        frame_layout.addWidget(header)

        scroll_area = QScrollArea(frame)
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setStyleSheet("QScrollArea { background-color: transparent; border: none; }")

        self._cards_container = QWidget(scroll_area)
        self._cards_container.setStyleSheet("background-color: transparent; border: none;")
        self._cards_layout = QVBoxLayout(self._cards_container)
        self._cards_layout.setContentsMargins(0, 0, 0, 0)
        self._cards_layout.setSpacing(6)
        self._cards_layout.addStretch(1)

        scroll_area.setWidget(self._cards_container)
        frame_layout.addWidget(scroll_area, 1)
        outer_layout.addWidget(frame)

    @property
    def layer_cards(self) -> dict[str, LayerCardWidget]:
        """Return mapping of layer key ('__base__' or Layer.id) to its LayerCardWidget."""
        return dict(self._layer_cards)

    @property
    def ordered_layer_keys(self) -> tuple[str, ...]:
        """Return layer keys in visual top-to-bottom order (Layer N ... Layer 0 - bck)."""
        return self._ordered_keys

    def set_document(self, document: CanvasDocument | None) -> None:
        """Rebuild the Layer Lane cards from the current CanvasDocument state."""
        self._clear_cards()
        if document is None:
            return

        ordered: list[str] = []

        # Photoshop stacking order: highest layer (Layer N) at top down to Layer 1
        for layer in reversed(document.layers):
            card = LayerCardWidget(
                layer_key=layer.id,
                title=layer.name,
                thumbnail=_render_layer_thumbnail(layer),
                is_visible=layer.visible,
                is_active=(layer.id == document.active_layer_id),
                allow_delete=True,
                parent=self._cards_container,
            )
            layer_id = layer.id
            card.visibility_toggled.connect(
                lambda lid=layer_id: self.layer_visibility_toggled.emit(lid)
            )
            card.delete_requested.connect(
                lambda lid=layer_id: self.layer_delete_requested.emit(lid)
            )
            card.card_clicked.connect(lambda lid=layer_id: self.layer_selected.emit(lid))
            self._cards_layout.insertWidget(self._cards_layout.count() - 1, card)
            self._layer_cards[layer.id] = card
            ordered.append(layer.id)

        # Layer 0 - bck (original screenshot) fixed at the bottom without a delete basket
        base_thumb = _render_pixmap_thumbnail(base_image_to_pixmap(document.base_image))
        base_card = LayerCardWidget(
            layer_key=BASE_LAYER_KEY,
            title="Layer 0 - bck",
            thumbnail=base_thumb,
            is_visible=document.base_image_visible,
            is_active=False,
            allow_delete=False,
            parent=self._cards_container,
        )
        base_card.visibility_toggled.connect(self.base_visibility_toggled.emit)
        self._cards_layout.insertWidget(self._cards_layout.count() - 1, base_card)
        self._layer_cards[BASE_LAYER_KEY] = base_card
        ordered.append(BASE_LAYER_KEY)

        self._ordered_keys = tuple(ordered)

    def _clear_cards(self) -> None:
        self._layer_cards.clear()
        self._ordered_keys = ()
        while self._cards_layout.count() > 1:
            item = self._cards_layout.takeAt(0)
            if item is not None:
                widget = item.widget()
                if widget is not None:
                    widget.deleteLater()
