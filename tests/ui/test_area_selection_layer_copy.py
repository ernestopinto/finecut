"""UI tests for Area Selection marquee and right-click 'Layer via copy' object layers."""

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QGraphicsSceneContextMenuEvent, QMenu
from pytest import MonkeyPatch
from pytestqt.qtbot import QtBot

from finecut.domain.models import BaseImage, CanvasTool, ImageObject, Point
from finecut.infrastructure.screen_capturer import base_image_to_pixmap, pixmap_to_base_image
from finecut.ui.main_window import FinecutMainWindow
from tests.ui.test_main_window import FakeScreenCapturer


def _patterned_base_image(width: int = 400, height: int = 300) -> BaseImage:
    """Create a deterministic base screenshot with a distinct green patch at (40..120, 40..100)."""
    pixmap = QPixmap(width, height)
    pixmap.fill(QColor("#F8FAFC"))
    painter = QPainter(pixmap)
    painter.fillRect(40, 40, 80, 60, QColor("#22B14C"))
    painter.end()
    return pixmap_to_base_image(pixmap)


def _load_window_with_patterned_crop(qtbot: QtBot) -> FinecutMainWindow:
    window = FinecutMainWindow(screen_capturer=FakeScreenCapturer(400, 300))
    qtbot.addWidget(window)
    window.resize(700, 520)
    window.show()
    window._on_snip_captured(_patterned_base_image())
    return window


def _drag_scene(window: FinecutMainWindow, start: QPointF, end: QPointF) -> None:
    viewport = window.canvas_view.viewport()
    p_start = window.canvas_view.mapFromScene(start)
    p_end = window.canvas_view.mapFromScene(end)
    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p_start)
    QTest.mouseMove(viewport, p_end)
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p_end)


def test_area_selection_marquee_and_escape_or_tool_switch_clears_it(qtbot: QtBot) -> None:
    """Verify dragging in Area Selection draws a clamped marquee and Esc/tool switch clears it."""
    window = _load_window_with_patterned_crop(qtbot)
    window.area_selection_tool_button.click()
    assert window.canvas_scene.active_tool == CanvasTool.AREA_SELECT

    _drag_scene(window, QPointF(40.0, 40.0), QPointF(120.0, 100.0))
    sel = window.canvas_scene.selection_rect
    assert sel is not None
    assert round(sel.x()) == 40
    assert round(sel.y()) == 40
    assert round(sel.width()) == 80
    assert round(sel.height()) == 60

    # Escape clears the active selection marquee
    window.canvas_scene.clear_active_interaction()
    assert window.canvas_scene.selection_rect is None

    # Switching away from Area Selection also clears the marquee
    _drag_scene(window, QPointF(50.0, 50.0), QPointF(110.0, 90.0))
    assert window.canvas_scene.selection_rect is not None
    window.draw_tool_button.click()
    assert window.canvas_scene.selection_rect is None


def test_right_click_inside_selection_layer_via_copy_copies_base_image_only(
    qtbot: QtBot,
    monkeypatch: MonkeyPatch,
) -> None:
    """Verify right-click inside selection offers 'Layer via copy' and copies base image pixels."""
    window = _load_window_with_patterned_crop(qtbot)

    # Draw a red stroke over the green patch first to verify copy reads only the base screenshot
    _drag_scene(window, QPointF(45.0, 70.0), QPointF(115.0, 70.0))
    assert len(window.canvas_scene.stroke_items) == 1

    window.area_selection_tool_button.click()
    _drag_scene(window, QPointF(40.0, 40.0), QPointF(120.0, 100.0))
    assert window.canvas_scene.selection_rect is not None

    menu_actions: list[str] = []

    def _fake_exec_menu(menu: QMenu, _pos: QPoint) -> None:
        menu_actions.extend(action.text() for action in menu.actions())
        if menu.actions():
            menu.actions()[0].trigger()

    monkeypatch.setattr(window.canvas_scene, "_exec_context_menu", _fake_exec_menu)

    # Right-click outside the selection should not open the menu
    outside_event = QGraphicsSceneContextMenuEvent(
        QGraphicsSceneContextMenuEvent.Type.GraphicsSceneContextMenu
    )
    outside_event.setScenePos(QPointF(250.0, 220.0))
    outside_event.setScreenPos(QPoint(250, 220))
    window.canvas_scene.contextMenuEvent(outside_event)
    assert menu_actions == []

    # Right-click inside the selection should show "Layer via copy" and create Layer 2
    inside_event = QGraphicsSceneContextMenuEvent(
        QGraphicsSceneContextMenuEvent.Type.GraphicsSceneContextMenu
    )
    inside_event.setScenePos(QPointF(80.0, 70.0))
    inside_event.setScreenPos(QPoint(80, 70))
    window.canvas_scene.contextMenuEvent(inside_event)

    assert menu_actions == ["Layer via copy"]
    assert window.canvas_scene.selection_rect is None

    doc = window.document_controller.current_document
    assert doc is not None
    assert len(doc.layers) == 2
    assert doc.layers[1].name == "Layer 2"
    assert len(window.canvas_scene.image_items) == 1

    image_obj = next(obj for obj in doc.visible_objects() if isinstance(obj, ImageObject))
    assert image_obj.position == Point(40.0, 40.0)

    # Copied center pixel must be the base screenshot green (#22B14C), not the red stroke
    copied_img = base_image_to_pixmap(image_obj.image).toImage()
    center_color = copied_img.pixelColor(copied_img.width() // 2, copied_img.height() // 2)
    assert center_color.name().upper() == "#22B14C"
    assert "Layer 2" in window.statusBar().currentMessage()


def test_copied_layer_stays_unselected_until_move_tool_and_supports_undo_delete_and_flatten(
    qtbot: QtBot,
) -> None:
    """Verify Layer N+1 has no selection outline after copy and only moves with the Move tool."""
    window = _load_window_with_patterned_crop(qtbot)
    window.area_selection_tool_button.click()

    _drag_scene(window, QPointF(40.0, 40.0), QPointF(120.0, 100.0))
    assert window.canvas_scene.trigger_layer_via_copy() is True

    image_items = list(window.canvas_scene.image_items.values())
    assert len(image_items) == 1
    layer_item = image_items[0]
    assert window.canvas_scene.selection_rect is None
    assert layer_item.isSelected() is False
    assert layer_item.pos() == QPointF(40.0, 40.0)

    # Dragging in Area Selection mode must NOT move the copied layer; it creates a new marquee
    _drag_scene(window, QPointF(80.0, 70.0), QPointF(180.0, 140.0))
    assert layer_item.pos() == QPointF(40.0, 40.0)
    assert window.canvas_scene.selection_rect is not None

    # Switching to the Move tool clears marquee and allows single click-and-drag movement
    window.move_tool_button.click()
    assert window.canvas_scene.selection_rect is None
    _drag_scene(window, QPointF(80.0, 70.0), QPointF(220.0, 170.0))
    assert layer_item.pos() != QPointF(40.0, 40.0)

    doc = window.document_controller.current_document
    assert doc is not None
    moved_obj = doc.visible_objects()[0]
    assert isinstance(moved_obj, ImageObject)
    assert moved_obj.position == Point(float(layer_item.pos().x()), float(layer_item.pos().y()))

    # Flattened image contains the green copied layer at its new location
    flattened = base_image_to_pixmap(window.canvas_scene.render_flattened_image()).toImage()
    new_center_x = round(moved_obj.position.x + 40)
    new_center_y = round(moved_obj.position.y + 30)
    assert flattened.pixelColor(new_center_x, new_center_y).name().upper() == "#22B14C"

    # Undo restores original position; second Undo removes Layer 2
    assert window.undo_action() is True
    doc_after_undo_move = window.document_controller.current_document
    assert doc_after_undo_move is not None
    assert doc_after_undo_move.visible_objects()[0].position == Point(40.0, 40.0)

    assert window.undo_action() is True
    doc_after_undo_copy = window.document_controller.current_document
    assert doc_after_undo_copy is not None
    assert len(doc_after_undo_copy.layers) == 1
    assert len(window.canvas_scene.image_items) == 0

    # Redo restores Layer 2, then selecting in Move mode + Delete removes the copied layer object
    assert window.redo_action() is True
    assert len(window.canvas_scene.image_items) == 1
    restored_id = next(iter(window.canvas_scene.image_items))
    window.canvas_scene.select_object(restored_id)
    assert window.delete_selected_objects() == 1
    assert len(window.canvas_scene.image_items) == 0
