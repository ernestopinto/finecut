"""UI tests for freehand drawing in Red/Blue/Black and double-click-to-move stroke objects."""

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPixmap
from PySide6.QtTest import QTest
from pytestqt.qtbot import QtBot

from finecut.domain.models import BaseImage, Point, StrokeColor, StrokeObject
from finecut.infrastructure.screen_capturer import pixmap_to_base_image
from finecut.ui.items.stroke_item import (
    SELECTION_HIGHLIGHT_OFFSET_PX,
    StrokeGraphicsItem,
    build_painter_path,
    smooth_points,
)
from finecut.ui.main_window import FinecutMainWindow
from tests.ui.test_main_window import FakeScreenCapturer


def _sample_base_image(width: int = 500, height: int = 400) -> BaseImage:
    pixmap = QPixmap(width, height)
    pixmap.fill(QColor("#FFFFFF"))
    return pixmap_to_base_image(pixmap)


def _load_window_with_crop(qtbot: QtBot) -> FinecutMainWindow:
    window = FinecutMainWindow(screen_capturer=FakeScreenCapturer(500, 400))
    qtbot.addWidget(window)
    window.resize(700, 560)
    window.show()
    window._on_snip_captured(_sample_base_image())
    return window


def test_toolbar_color_buttons_switch_active_color(qtbot: QtBot) -> None:
    """Verify selecting Red, Blue, and Black swatches updates controller and scene color."""
    window = _load_window_with_crop(qtbot)

    def _current_colors() -> tuple[StrokeColor, StrokeColor, StrokeColor]:
        return (
            window.color_swatch_picker.active_color,
            window.document_controller.active_color,
            window.canvas_scene.active_color,
        )

    assert window.color_swatch_picker.swatch_buttons[StrokeColor.RED].isChecked() is True
    assert _current_colors() == (StrokeColor.RED, StrokeColor.RED, StrokeColor.RED)

    window.color_swatch_picker.swatch_buttons[StrokeColor.BLUE].click()
    assert window.color_swatch_picker.swatch_buttons[StrokeColor.BLUE].isChecked() is True
    assert window.color_swatch_picker.swatch_buttons[StrokeColor.RED].isChecked() is False
    assert _current_colors() == (StrokeColor.BLUE, StrokeColor.BLUE, StrokeColor.BLUE)

    window.color_swatch_picker.swatch_buttons[StrokeColor.BLACK].click()
    assert window.color_swatch_picker.swatch_buttons[StrokeColor.BLACK].isChecked() is True
    assert window.color_swatch_picker.swatch_buttons[StrokeColor.BLUE].isChecked() is False
    assert _current_colors() == (StrokeColor.BLACK, StrokeColor.BLACK, StrokeColor.BLACK)


def test_freehand_drawing_creates_n_independent_stroke_objects(qtbot: QtBot) -> None:
    """Verify dragging on the canvas creates n independent strokes in Red, Blue, and Black."""
    window = _load_window_with_crop(qtbot)
    viewport = window.canvas_view.viewport()

    p1_start = window.canvas_view.mapFromScene(QPointF(40.0, 40.0))
    p1_end = window.canvas_view.mapFromScene(QPointF(140.0, 90.0))
    QTest.mousePress(
        viewport,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        p1_start,
    )
    QTest.mouseMove(viewport, p1_end)
    QTest.mouseRelease(
        viewport,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        p1_end,
    )

    window.color_swatch_picker.swatch_buttons[StrokeColor.BLUE].click()
    p2_start = window.canvas_view.mapFromScene(QPointF(60.0, 120.0))
    p2_end = window.canvas_view.mapFromScene(QPointF(180.0, 180.0))
    QTest.mousePress(
        viewport,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        p2_start,
    )
    QTest.mouseMove(viewport, p2_end)
    QTest.mouseRelease(
        viewport,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        p2_end,
    )

    window.color_swatch_picker.swatch_buttons[StrokeColor.BLACK].click()
    p3_start = window.canvas_view.mapFromScene(QPointF(80.0, 200.0))
    p3_end = window.canvas_view.mapFromScene(QPointF(220.0, 250.0))
    QTest.mousePress(
        viewport,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        p3_start,
    )
    QTest.mouseMove(viewport, p3_end)
    QTest.mouseRelease(
        viewport,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        p3_end,
    )

    doc = window.document_controller.current_document
    assert doc is not None
    strokes = [obj for obj in doc.visible_objects() if isinstance(obj, StrokeObject)]
    assert len(strokes) == 3
    assert [s.color for s in strokes] == [
        StrokeColor.RED,
        StrokeColor.BLUE,
        StrokeColor.BLACK,
    ]
    assert len(window.canvas_scene.stroke_items) == 3


def test_move_tool_single_drag_updates_stroke_position_and_draw_mode_stays_locked(
    qtbot: QtBot,
) -> None:
    """Verify strokes only move when the Move tool is active and stay locked in Draw mode."""
    window = _load_window_with_crop(qtbot)
    viewport = window.canvas_view.viewport()

    start_pt = QPointF(100.0, 100.0)
    mid_pt = QPointF(150.0, 100.0)
    end_pt = QPointF(200.0, 100.0)

    QTest.mousePress(
        viewport,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        window.canvas_view.mapFromScene(start_pt),
    )
    QTest.mouseMove(viewport, window.canvas_view.mapFromScene(mid_pt))
    QTest.mouseRelease(
        viewport,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        window.canvas_view.mapFromScene(end_pt),
    )

    stroke_items = list(window.canvas_scene.stroke_items.values())
    assert len(stroke_items) == 1
    stroke_item = stroke_items[0]
    assert stroke_item.is_move_enabled is False
    assert stroke_item.pos() == QPointF(0.0, 0.0)

    # Switch to Move tool -> single click-and-drag repositions the stroke
    window.move_tool_button.click()
    assert stroke_item.is_move_enabled is True

    mid_view_pt: QPoint = window.canvas_view.mapFromScene(mid_pt)
    drag_target_view_pt: QPoint = window.canvas_view.mapFromScene(QPointF(200.0, 160.0))
    QTest.mousePress(
        viewport,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        mid_view_pt,
    )
    QTest.mouseMove(viewport, drag_target_view_pt)
    QTest.mouseRelease(
        viewport,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        drag_target_view_pt,
    )

    assert stroke_item.pos() != QPointF(0.0, 0.0)
    doc = window.document_controller.current_document
    assert doc is not None
    stored_stroke = doc.visible_objects()[0]
    assert stored_stroke.position == Point(
        float(stroke_item.pos().x()),
        float(stroke_item.pos().y()),
    )

    # Switching back to Draw locks strokes again and draws a new stroke
    window.draw_tool_button.click()
    assert stroke_item.is_move_enabled is False
    empty_start = window.canvas_view.mapFromScene(QPointF(20.0, 20.0))
    empty_end = window.canvas_view.mapFromScene(QPointF(50.0, 20.0))
    QTest.mousePress(
        viewport,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        empty_start,
    )
    QTest.mouseMove(viewport, empty_end)
    QTest.mouseRelease(
        viewport,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        empty_end,
    )
    assert len(window.canvas_scene.stroke_items) == 2


def test_stroke_path_uses_smooth_quadratic_bezier_and_reduces_staircase_jitter() -> None:
    """Verify diagonal staircase points are smoothed and rendered via quadratic Bezier curves."""
    jagged_diagonal = (
        Point(0.0, 0.0),
        Point(4.0, 0.0),
        Point(4.0, 4.0),
        Point(8.0, 4.0),
        Point(8.0, 8.0),
        Point(12.0, 8.0),
        Point(12.0, 12.0),
    )
    smoothed = smooth_points(jagged_diagonal)

    assert smoothed[0] == jagged_diagonal[0]
    assert smoothed[-1] == jagged_diagonal[-1]
    raw_deviation = sum(abs(pt.x - pt.y) for pt in jagged_diagonal)
    smoothed_deviation = sum(abs(pt.x - pt.y) for pt in smoothed)
    assert smoothed_deviation < raw_deviation

    path = build_painter_path(jagged_diagonal)
    element_types = [path.elementAt(i).type for i in range(path.elementCount())]
    assert QPainterPath.ElementType.CurveToElement in element_types
    end_el = path.elementAt(path.elementCount() - 1)
    assert (end_el.x, end_el.y) == (12.0, 12.0)


def test_stroke_bounding_rect_contains_selection_highlight_and_leaves_no_ghost_trail(
    qtbot: QtBot,
) -> None:
    """Verify StrokeGraphicsItem.boundingRect() covers its selection highlight to prevent trails."""
    window = _load_window_with_crop(qtbot)
    viewport = window.canvas_view.viewport()

    stroke = StrokeObject(
        id="stroke-ghost-check",
        points=(Point(50.0, 50.0), Point(110.0, 110.0)),
        color=StrokeColor.RED,
        stroke_width=3.0,
        position=Point(0.0, 0.0),
        z_index=1,
    )
    stroke_item = window.canvas_scene.add_stroke_item(stroke)
    base_rect = super(StrokeGraphicsItem, stroke_item).boundingRect()
    highlight_rect = base_rect.adjusted(
        -SELECTION_HIGHLIGHT_OFFSET_PX,
        -SELECTION_HIGHLIGHT_OFFSET_PX,
        SELECTION_HIGHLIGHT_OFFSET_PX,
        SELECTION_HIGHLIGHT_OFFSET_PX,
    )
    assert stroke_item.boundingRect().contains(highlight_rect)

    window.move_tool_button.click()
    stroke_item.setSelected(True)
    qtbot.waitExposed(window)
    old_highlight_corner = window.canvas_view.mapFromScene(
        stroke_item.mapToScene(highlight_rect.topLeft())
    )

    # Move the selected stroke far away and verify the old highlight area repaints cleanly to white
    stroke_item.setPos(220.0, 160.0)
    viewport.repaint()

    grabbed = viewport.grab().toImage()
    pixel_color = grabbed.pixelColor(old_highlight_corner)
    assert pixel_color == QColor("#FFFFFF")
