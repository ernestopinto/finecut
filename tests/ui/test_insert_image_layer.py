"""UI tests for inserting external images as new layers (or Base Image when empty)."""

from pathlib import Path

from PySide6.QtGui import QColor, QImage, QPixmap
from pytestqt.qtbot import QtBot

from finecut.domain.models import BaseImage, CanvasTool
from finecut.infrastructure.screen_capturer import pixmap_to_base_image
from finecut.ui.main_window import FinecutMainWindow
from tests.ui.test_main_window import FakeScreenCapturer


def _save_png(path: Path, width: int, height: int, color: str) -> Path:
    img = QImage(width, height, QImage.Format.Format_ARGB32)
    img.fill(QColor(color))
    assert img.save(str(path)) is True
    return path


def _sample_base_image(width: int = 400, height: int = 300) -> BaseImage:
    pixmap = QPixmap(width, height)
    pixmap.fill(QColor("#FFFFFF"))
    return pixmap_to_base_image(pixmap)


def test_insert_image_when_canvas_empty_loads_as_base_image(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Verify inserting an image with no document open loads it as the Base Image."""
    window = FinecutMainWindow(screen_capturer=FakeScreenCapturer(400, 300))
    qtbot.addWidget(window)
    window.show()

    img_path = _save_png(tmp_path / "starter-photo.png", 360, 240, "#99D9EA")
    assert window.insert_image_from_file(img_path) is True

    doc = window.document_controller.current_document
    assert doc is not None
    assert doc.base_image.width == 360
    assert doc.base_image.height == 240
    assert len(doc.layers) == 1
    assert doc.layers[0].name == "Base Image"


def test_insert_image_adds_named_layer_centers_switches_to_move_and_supports_undo(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Verify inserting an image onto an open document creates a named, movable, undoable layer."""
    window = FinecutMainWindow(screen_capturer=FakeScreenCapturer(400, 300))
    qtbot.addWidget(window)
    window.resize(860, 520)
    window.show()
    window._on_snip_captured(_sample_base_image(400, 300))

    # Small image stays 1:1 and is centered
    logo_path = _save_png(tmp_path / "company-logo.png", 100, 60, "#E53935")
    assert window.insert_image_from_file(logo_path) is True

    doc = window.document_controller.current_document
    assert doc is not None
    assert len(doc.layers) == 2
    assert doc.layers[1].name == "company-logo"
    assert window.canvas_scene.active_tool == CanvasTool.MOVE
    assert len(window.canvas_scene.selected_object_ids()) == 1

    item = next(iter(window.canvas_scene.image_items.values()))
    assert round(item.pos().x()) == 150
    assert round(item.pos().y()) == 120
    assert window.layer_lane.layer_cards[doc.layers[1].id].title_label.toolTip() == "company-logo"

    # Oversized image scales down to fit within 80% of canvas (320 x 240)
    huge_path = _save_png(tmp_path / "huge-wallpaper.png", 1600, 800, "#22B14C")
    assert window.insert_image_from_file(huge_path) is True

    doc_after = window.document_controller.current_document
    assert doc_after is not None
    assert len(doc_after.layers) == 3
    assert doc_after.layers[2].name == "huge-wallpaper"
    huge_obj = doc_after.layers[2].objects[0]
    assert hasattr(huge_obj, "image")
    assert huge_obj.image.width == 320
    assert huge_obj.image.height == 160

    # Unsupported layered format (.psd) is rejected cleanly without mutating document
    bad_psd = tmp_path / "mockup.psd"
    bad_psd.write_bytes(b"8BPS")
    assert window.insert_image_from_file(bad_psd) is False
    assert window.document_controller.current_document is not None
    assert len(window.document_controller.current_document.layers) == 3

    # Undo removes the huge-wallpaper layer
    assert window.undo_action() is True
    assert window.document_controller.current_document is not None
    assert len(window.document_controller.current_document.layers) == 2
