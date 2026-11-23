"""UI tests for right-click 'Remove Content' content-aware removal and Undo/Redo."""

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QGraphicsSceneContextMenuEvent, QMenu
from pytest import MonkeyPatch
from pytestqt.qtbot import QtBot

from finecut.domain.models import BaseImage, ImageObject, Point
from finecut.infrastructure.screen_capturer import base_image_to_pixmap, pixmap_to_base_image
from finecut.ui.main_window import FinecutMainWindow
from tests.ui.test_main_window import FakeScreenCapturer


def _sample_image_with_green_box(width: int = 320, height: int = 240) -> BaseImage:
    """Create a white base screenshot containing a solid green box at (80..140, 70..120)."""
    pixmap = QPixmap(width, height)
    pixmap.fill(QColor("#FFFFFF"))
    painter = QPainter(pixmap)
    painter.fillRect(80, 70, 60, 50, QColor("#22B14C"))
    painter.end()
    return pixmap_to_base_image(pixmap)


def _drag_scene(window: FinecutMainWindow, start: QPointF, end: QPointF) -> None:
    viewport = window.canvas_view.viewport()
    p_start = window.canvas_view.mapFromScene(start)
    p_end = window.canvas_view.mapFromScene(end)
    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p_start)
    QTest.mouseMove(viewport, p_end)
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p_end)


def test_right_click_remove_content_erases_selection_and_supports_undo_redo(
    qtbot: QtBot,
    monkeypatch: MonkeyPatch,
) -> None:
    """Verify 'Remove Content' appears in selection menu, removes content in-place, and undoes."""
    window = FinecutMainWindow(screen_capturer=FakeScreenCapturer(320, 240))
    qtbot.addWidget(window)
    window.resize(700, 520)
    window.show()
    window._on_snip_captured(_sample_image_with_green_box())

    window.area_selection_tool_button.click()
    _drag_scene(window, QPointF(74.0, 64.0), QPointF(146.0, 126.0))
    assert window.canvas_scene.selection_rect is not None

    menu_actions: list[str] = []

    def _fake_exec_menu(menu: QMenu, _pos: QPoint) -> None:
        menu_actions.extend(action.text() for action in menu.actions())
        for action in menu.actions():
            if action.text() == "Remove Content":
                action.trigger()
                return

    monkeypatch.setattr(window.canvas_scene, "_exec_context_menu", _fake_exec_menu)

    ctx_event = QGraphicsSceneContextMenuEvent(
        QGraphicsSceneContextMenuEvent.Type.GraphicsSceneContextMenu
    )
    ctx_event.setScenePos(QPointF(110.0, 95.0))
    ctx_event.setScreenPos(QPoint(110, 95))
    window.canvas_scene.contextMenuEvent(ctx_event)

    assert menu_actions == ["Layer via copy", "Remove Content"]
    assert window.canvas_scene.selection_rect is None

    doc = window.document_controller.current_document
    assert doc is not None
    # In-place base_image update keeps Layer Lane clean (no extra patch layers added)
    assert len(doc.layers) == 1

    # Center of the former green box is now filled with white background
    updated_img = base_image_to_pixmap(doc.base_image).toImage()
    removed_pixel = updated_img.pixelColor(110, 95)
    assert removed_pixel.red() >= 245
    assert removed_pixel.green() >= 245
    assert removed_pixel.blue() >= 245

    # Undo restores the original green box
    assert window.undo_action() is True
    restored_doc = window.document_controller.current_document
    assert restored_doc is not None
    restored_pixel = base_image_to_pixmap(restored_doc.base_image).toImage().pixelColor(110, 95)
    assert restored_pixel == QColor("#22B14C")

    # Redo reapplies the removal
    assert window.redo_action() is True
    redone_doc = window.document_controller.current_document
    assert redone_doc is not None
    redone_pixel = base_image_to_pixmap(redone_doc.base_image).toImage().pixelColor(110, 95)
    assert redone_pixel.red() >= 245
    assert redone_pixel.green() >= 245
    assert redone_pixel.blue() >= 245


def test_remove_content_targets_copied_image_layer_without_mutating_base_image(
    qtbot: QtBot,
) -> None:
    """Verify Remove Content edits a visible ImageObject layer in-place without mutating Layer 0."""
    window = FinecutMainWindow(screen_capturer=FakeScreenCapturer(320, 240))
    qtbot.addWidget(window)
    window.resize(700, 520)
    window.show()
    window._on_snip_captured(_sample_image_with_green_box())

    # Add a copied image layer at (160, 40) containing a white background with a red box inside it
    layer_pixmap = QPixmap(120, 120)
    layer_pixmap.fill(QColor("#FFFFFF"))
    painter = QPainter(layer_pixmap)
    painter.fillRect(35, 35, 40, 40, QColor("#E53935"))
    painter.end()
    _, image_obj = window.document_controller.add_image_layer(
        image=pixmap_to_base_image(layer_pixmap),
        position=Point(160.0, 40.0),
    )
    doc = window.document_controller.current_document
    assert doc is not None
    original_base_bytes = doc.base_image.png_bytes
    window.canvas_scene.set_document(doc)

    # Select over the red box on Layer 2 in scene coords: (160+30, 40+30) -> (160+80, 40+80)
    window.area_selection_tool_button.click()
    _drag_scene(window, QPointF(190.0, 70.0), QPointF(240.0, 120.0))
    assert window.canvas_scene.trigger_remove_content() is True

    updated_doc = window.document_controller.current_document
    assert updated_doc is not None
    # Layer 0 base image must remain untouched
    assert updated_doc.base_image.png_bytes == original_base_bytes

    # Layer 2 ImageObject should have its red box removed (filled with white)
    updated_img_obj = next(
        obj
        for obj in updated_doc.visible_objects()
        if isinstance(obj, ImageObject) and obj.id == image_obj.id
    )
    center_pixel = base_image_to_pixmap(updated_img_obj.image).toImage().pixelColor(55, 55)
    assert center_pixel.red() >= 245
    assert center_pixel.green() >= 245
    assert center_pixel.blue() >= 245

    # Undo restores the red box on Layer 2
    assert window.undo_action() is True
    undone_doc = window.document_controller.current_document
    assert undone_doc is not None
    restored_img_obj = next(
        obj
        for obj in undone_doc.visible_objects()
        if isinstance(obj, ImageObject) and obj.id == image_obj.id
    )
    restored_pixel = base_image_to_pixmap(restored_img_obj.image).toImage().pixelColor(55, 55)
    assert restored_pixel == QColor("#E53935")
