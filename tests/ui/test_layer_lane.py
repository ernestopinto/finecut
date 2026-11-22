"""UI tests for the right-side Layer Lane (Layer N down to Layer 0 - bck)."""

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtTest import QTest
from pytestqt.qtbot import QtBot

from finecut.domain.models import BaseImage
from finecut.infrastructure.screen_capturer import base_image_to_pixmap, pixmap_to_base_image
from finecut.ui.layer_lane import BASE_LAYER_KEY
from finecut.ui.main_window import FinecutMainWindow
from tests.ui.test_main_window import FakeScreenCapturer


def _patterned_base_image(width: int = 400, height: int = 300) -> BaseImage:
    pixmap = QPixmap(width, height)
    pixmap.fill(QColor("#FFFFFF"))
    painter = QPainter(pixmap)
    painter.fillRect(40, 40, 80, 60, QColor("#22B14C"))
    painter.end()
    return pixmap_to_base_image(pixmap)


def _drag_scene(window: FinecutMainWindow, start: QPointF, end: QPointF) -> None:
    viewport = window.canvas_view.viewport()
    p_start = window.canvas_view.mapFromScene(start)
    p_end = window.canvas_view.mapFromScene(end)
    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p_start)
    QTest.mouseMove(viewport, p_end)
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p_end)


def test_layer_lane_stacks_top_to_bottom_and_omits_basket_on_layer_0(qtbot: QtBot) -> None:
    """Verify Layer Lane sits on the right, stacks Layer N..Layer 0 - bck, and hides L0 basket."""
    window = FinecutMainWindow(screen_capturer=FakeScreenCapturer(400, 300))
    qtbot.addWidget(window)
    window.resize(860, 520)
    window.show()
    window._on_snip_captured(_patterned_base_image())
    qtbot.waitExposed(window)

    # Layer Lane is docked on the right side of the canvas view
    assert window.layer_lane.isVisible() is True
    assert window.layer_lane.x() >= window.canvas_view.x() + window.canvas_view.width() - 2

    # Initial order: Layer 1 at top, Layer 0 - bck at bottom
    assert list(window.layer_lane.ordered_layer_keys) == ["layer-1", BASE_LAYER_KEY]
    base_card = window.layer_lane.layer_cards[BASE_LAYER_KEY]
    assert base_card.title_label.text() == "Layer 0 - bck"
    assert base_card.delete_button is None
    assert base_card.thumbnail_label.pixmap().isNull() is False

    # Create Layer 2 via copy -> Layer 2 stacks above Layer 1 and Layer 0 - bck
    window.area_selection_tool_button.click()
    _drag_scene(window, QPointF(40.0, 40.0), QPointF(120.0, 100.0))
    assert window.canvas_scene.trigger_layer_via_copy() is True

    assert list(window.layer_lane.ordered_layer_keys) == ["layer-2", "layer-1", BASE_LAYER_KEY]
    layer_2_card = window.layer_lane.layer_cards["layer-2"]
    assert layer_2_card.title_label.text() == "Layer 2"
    assert layer_2_card.delete_button is not None
    assert layer_2_card.thumbnail_label.pixmap().isNull() is False


def test_layer_lane_eye_toggle_and_basket_delete_sync_with_canvas_and_undo(qtbot: QtBot) -> None:
    """Verify Eye hides/shows Layer 0 and Layer 2 on canvas/export, and Basket deletes Layer 2."""
    window = FinecutMainWindow(screen_capturer=FakeScreenCapturer(400, 300))
    qtbot.addWidget(window)
    window.resize(860, 520)
    window.show()
    window._on_snip_captured(_patterned_base_image())

    window.area_selection_tool_button.click()
    _drag_scene(window, QPointF(40.0, 40.0), QPointF(120.0, 100.0))
    assert window.canvas_scene.trigger_layer_via_copy() is True

    # Switch to Move tool to drag copied Layer 2 onto a white area
    window.move_tool_button.click()
    _drag_scene(window, QPointF(80.0, 70.0), QPointF(240.0, 180.0))
    moved_item = next(iter(window.canvas_scene.image_items.values()))
    check_x = round(moved_item.pos().x() + 40)
    check_y = round(moved_item.pos().y() + 30)

    # Toggle Layer 0 - bck eye off -> base pixmap is hidden
    window.layer_lane.layer_cards[BASE_LAYER_KEY].visibility_button.click()
    assert window.canvas_scene.base_pixmap_item is not None
    assert window.canvas_scene.base_pixmap_item.isVisible() is False

    # Undo restores Layer 0 - bck visibility
    assert window.undo_action() is True
    assert window.canvas_scene.base_pixmap_item is not None
    assert window.canvas_scene.base_pixmap_item.isVisible() is True

    # Toggle Layer 2 eye off -> hidden from scene and flattened export
    window.layer_lane.layer_cards["layer-2"].visibility_button.click()
    assert len(window.canvas_scene.image_items) == 0
    hidden_export = base_image_to_pixmap(window.canvas_scene.render_flattened_image()).toImage()
    assert hidden_export.pixelColor(check_x, check_y).name().upper() == "#FFFFFF"

    # Toggle Layer 2 eye back on -> visible again in scene and flattened export
    window.layer_lane.layer_cards["layer-2"].visibility_button.click()
    assert len(window.canvas_scene.image_items) == 1
    shown_export = base_image_to_pixmap(window.canvas_scene.render_flattened_image()).toImage()
    assert shown_export.pixelColor(check_x, check_y).name().upper() == "#22B14C"

    # Click Basket on Layer 2 -> removes Layer 2; Undo restores it
    delete_btn = window.layer_lane.layer_cards["layer-2"].delete_button
    assert delete_btn is not None
    delete_btn.click()
    assert "layer-2" not in window.layer_lane.layer_cards
    assert len(window.canvas_scene.image_items) == 0

    assert window.undo_action() is True
    assert "layer-2" in window.layer_lane.layer_cards
    assert len(window.canvas_scene.image_items) == 1


def test_selecting_object_on_canvas_syncs_active_layer_in_layer_lane(qtbot: QtBot) -> None:
    """Verify clicking an object on the canvas in Move mode highlights its layer in Layer Lane."""
    window = FinecutMainWindow(screen_capturer=FakeScreenCapturer(400, 300))
    qtbot.addWidget(window)
    window.resize(860, 520)
    window.show()
    window._on_snip_captured(_patterned_base_image())

    # Draw a stroke on Layer 1 at (200..300, 200)
    _drag_scene(window, QPointF(200.0, 200.0), QPointF(300.0, 200.0))

    # Create Layer 2 via copy at (40..120, 40..100) -> Layer 2 becomes active
    window.area_selection_tool_button.click()
    _drag_scene(window, QPointF(40.0, 40.0), QPointF(120.0, 100.0))
    assert window.canvas_scene.trigger_layer_via_copy() is True

    doc = window.document_controller.current_document
    assert doc is not None
    assert doc.active_layer_id == "layer-2"

    # Switch to Move tool and click the stroke on Layer 1 -> Layer 1 becomes active in Layer Lane
    window.move_tool_button.click()
    viewport = window.canvas_view.viewport()
    stroke_view_pt = window.canvas_view.mapFromScene(QPointF(250.0, 200.0))
    QTest.mouseClick(
        viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, stroke_view_pt
    )

    doc = window.document_controller.current_document
    assert doc is not None
    assert doc.active_layer_id == "layer-1"
    assert "#EFF6FF" in window.layer_lane.layer_cards["layer-1"].styleSheet()

    # Click the copied image on Layer 2 -> Layer 2 becomes active again in Layer Lane
    layer2_view_pt = window.canvas_view.mapFromScene(QPointF(80.0, 70.0))
    QTest.mouseClick(
        viewport, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, layer2_view_pt
    )

    doc = window.document_controller.current_document
    assert doc is not None
    assert doc.active_layer_id == "layer-2"
    assert "#EFF6FF" in window.layer_lane.layer_cards["layer-2"].styleSheet()
