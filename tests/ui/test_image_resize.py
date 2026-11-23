"""UI tests for interactive 8-handle resizing of image layers (proportional, edge, undo/redo)."""

from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtTest import QTest
from pytestqt.qtbot import QtBot

from finecut.domain.models import BaseImage, ImageObject
from finecut.infrastructure.screen_capturer import base_image_to_pixmap, pixmap_to_base_image
from finecut.ui.main_window import FinecutMainWindow
from tests.ui.test_main_window import FakeScreenCapturer


def _sample_base_image(width: int = 500, height: int = 400) -> BaseImage:
    pixmap = QPixmap(width, height)
    pixmap.fill(QColor("#FFFFFF"))
    return pixmap_to_base_image(pixmap)


def _save_png(path: Path, width: int, height: int, color: str) -> Path:
    img = QImage(width, height, QImage.Format.Format_ARGB32)
    img.fill(QColor(color))
    assert img.save(str(path)) is True
    return path


def _drag_scene(
    window: FinecutMainWindow,
    start: QPointF,
    end: QPointF,
    modifiers: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier,
) -> None:
    viewport = window.canvas_view.viewport()
    p_start = window.canvas_view.mapFromScene(start)
    p_end = window.canvas_view.mapFromScene(end)
    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, modifiers, p_start)
    QTest.mouseMove(viewport, p_end)
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, modifiers, p_end)


def test_corner_handle_resizes_proportionally_by_default_and_undoes_atomically(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Verify dragging BR corner preserves 2:1 aspect ratio, exports resized, and undoes cleanly."""
    window = FinecutMainWindow(screen_capturer=FakeScreenCapturer(500, 400))
    qtbot.addWidget(window)
    window.resize(900, 620)
    window.show()
    window._on_snip_captured(_sample_base_image(500, 400))

    # Insert a 120x60 (2:1) red image -> centered at (190, 170), auto-selected in Move mode
    img_path = _save_png(tmp_path / "banner.png", 120, 60, "#E53935")
    assert window.insert_image_from_file(img_path) is True

    item = next(iter(window.canvas_scene.image_items.values()))
    orig_pos = item.pos()
    assert round(item.display_width) == 120
    assert round(item.display_height) == 60

    # Drag bottom-right corner outward by +80 px horizontally -> 200x100 (2:1 ratio preserved)
    br_start = QPointF(orig_pos.x() + 120.0, orig_pos.y() + 60.0)
    br_end = QPointF(orig_pos.x() + 200.0, orig_pos.y() + 90.0)
    _drag_scene(window, br_start, br_end)

    doc = window.document_controller.current_document
    assert doc is not None
    resized_obj = doc.layers[1].objects[0]
    assert isinstance(resized_obj, ImageObject)
    assert round(resized_obj.effective_width) == 200
    assert round(resized_obj.effective_height) == 100
    # Top-left anchor stayed fixed
    assert round(resized_obj.position.x) == round(orig_pos.x())
    assert round(resized_obj.position.y) == round(orig_pos.y())

    # Flattened export renders the enlarged red area cleanly
    exported = base_image_to_pixmap(window.canvas_scene.render_flattened_image()).toImage()
    assert exported.pixelColor(round(orig_pos.x() + 180), round(orig_pos.y() + 80)) == QColor(
        "#E53935"
    )

    # Single Undo restores original 120x60 size
    assert window.undo_action() is True
    undone_doc = window.document_controller.current_document
    assert undone_doc is not None
    restored_obj = undone_doc.layers[1].objects[0]
    assert isinstance(restored_obj, ImageObject)
    assert round(restored_obj.effective_width) == 120
    assert round(restored_obj.effective_height) == 60


def test_edge_handle_and_top_left_anchor_resize_independently(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Verify right-edge handle stretches width only and top-left handle shifts position."""
    window = FinecutMainWindow(screen_capturer=FakeScreenCapturer(500, 400))
    qtbot.addWidget(window)
    window.resize(900, 620)
    window.show()
    window._on_snip_captured(_sample_base_image(500, 400))

    img_path = _save_png(tmp_path / "box.png", 100, 100, "#1E88E5")
    assert window.insert_image_from_file(img_path) is True

    item = next(iter(window.canvas_scene.image_items.values()))
    orig_pos = item.pos()

    # Drag right midpoint handle outward by +60 px -> width=160, height stays 100
    right_mid = QPointF(orig_pos.x() + 100.0, orig_pos.y() + 50.0)
    _drag_scene(window, right_mid, QPointF(orig_pos.x() + 160.0, orig_pos.y() + 50.0))

    doc = window.document_controller.current_document
    assert doc is not None
    obj = doc.layers[1].objects[0]
    assert isinstance(obj, ImageObject)
    assert round(obj.effective_width) == 160
    assert round(obj.effective_height) == 100

    # Drag left midpoint handle rightward by +40 px -> right edge stays anchored, x moves +40
    left_mid = QPointF(orig_pos.x(), orig_pos.y() + 50.0)
    _drag_scene(window, left_mid, QPointF(orig_pos.x() + 40.0, orig_pos.y() + 50.0))

    doc2 = window.document_controller.current_document
    assert doc2 is not None
    obj2 = doc2.layers[1].objects[0]
    assert isinstance(obj2, ImageObject)
    assert round(obj2.position.x) == round(orig_pos.x() + 40.0)
    assert round(obj2.effective_width) == 120
    assert round(obj2.effective_height) == 100
