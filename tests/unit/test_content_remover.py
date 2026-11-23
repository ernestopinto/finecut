"""Unit tests for OpenCvContentRemover and DocumentController.replace_base_image."""

import cv2
import numpy as np

from finecut.application.document_controller import DocumentController
from finecut.domain.models import BaseImage, Rect
from finecut.infrastructure.content_remover import OpenCvContentRemover


def _make_base_image(
    width: int = 200,
    height: int = 160,
    bg_bgr: tuple[int, int, int] = (240, 220, 200),
    fg_rect: tuple[int, int, int, int] | None = (70, 50, 40, 30),
    fg_bgr: tuple[int, int, int] = (30, 30, 230),
    dpr: float = 1.0,
) -> BaseImage:
    """Create a synthetic BGR PNG BaseImage with an optional contrasting foreground rectangle."""
    img = np.full((height, width, 3), bg_bgr, dtype=np.uint8)
    if fg_rect is not None:
        x, y, w, h = fg_rect
        img[y : y + h, x : x + w] = fg_bgr
    ok, encoded = cv2.imencode(".png", img)
    assert ok
    return BaseImage(
        width=width,
        height=height,
        png_bytes=encoded.tobytes(),
        device_pixel_ratio=dpr,
    )


def _decode_bgr(image: BaseImage) -> np.ndarray[tuple[int, int, int], np.dtype[np.uint8]]:
    decoded = cv2.imdecode(np.frombuffer(image.png_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert decoded is not None
    return decoded  # type: ignore[return-value]


def test_opencv_content_remover_fills_contrasting_object_with_surrounding_background() -> None:
    """Verify Telea inpainting removes a contrasting rectangle and leaves outside pixels intact."""
    bg_bgr = (240, 220, 200)
    source = _make_base_image(
        width=200,
        height=160,
        bg_bgr=bg_bgr,
        fg_rect=(70, 50, 40, 30),
        fg_bgr=(20, 20, 235),
    )
    remover = OpenCvContentRemover()

    updated = remover.remove_content(source, Rect(x=66, y=46, width=48, height=38))

    assert updated.width == source.width
    assert updated.height == source.height
    assert updated.device_pixel_ratio == source.device_pixel_ratio

    result_arr = _decode_bgr(updated)
    center_pixel = tuple(int(c) for c in result_arr[65, 90])
    for actual, expected in zip(center_pixel, bg_bgr, strict=True):
        assert abs(actual - expected) <= 5

    # Pixels outside the selection remain identical
    corner_pixel = tuple(int(c) for c in result_arr[5, 5])
    assert corner_pixel == bg_bgr


def test_opencv_content_remover_preserves_horizon_without_pyramid_artifact() -> None:
    """Verify Shift-Map continues a sky/ocean horizon cleanly instead of forming a 45° pyramid."""
    sky_bgr = (230, 200, 170)
    ocean_bgr = (100, 80, 50)
    img = np.zeros((200, 300, 3), dtype=np.uint8)
    img[:120, :] = sky_bgr
    img[120:, :] = ocean_bgr
    img[60:150, 110:190] = (0, 0, 255)  # Object crossing the horizon
    ok, encoded = cv2.imencode(".png", img)
    assert ok

    source = BaseImage(width=300, height=200, png_bytes=encoded.tobytes())
    updated = OpenCvContentRemover().remove_content(source, Rect(x=105, y=55, width=90, height=100))
    result_arr = _decode_bgr(updated)

    # Upper part of removed region stays sky; lower part stays ocean (no upward ocean pyramid)
    sky_sample = tuple(int(c) for c in result_arr[80, 150])
    ocean_sample = tuple(int(c) for c in result_arr[140, 150])
    for actual, expected in zip(sky_sample, sky_bgr, strict=True):
        assert abs(actual - expected) <= 10
    for actual, expected in zip(ocean_sample, ocean_bgr, strict=True):
        assert abs(actual - expected) <= 10


def test_opencv_content_remover_handles_edge_selection_and_hidpi_scaling() -> None:
    """Verify edge-touching selections and 2.0x HiDPI scaling succeed without out-of-bounds."""
    bg_bgr = (250, 250, 250)
    # 200x160 physical pixels at 2.0 DPR -> 100x80 logical canvas
    source = _make_base_image(
        width=200,
        height=160,
        bg_bgr=bg_bgr,
        fg_rect=(0, 0, 30, 30),
        fg_bgr=(0, 0, 200),
        dpr=2.0,
    )
    remover = OpenCvContentRemover()

    updated = remover.remove_content(source, Rect(x=0, y=0, width=20, height=20))

    assert updated.width == 200
    assert updated.height == 160
    assert updated.device_pixel_ratio == 2.0

    result_arr = _decode_bgr(updated)
    pixel = tuple(int(c) for c in result_arr[10, 10])
    for actual, expected in zip(pixel, bg_bgr, strict=True):
        assert abs(actual - expected) <= 10


def test_document_controller_replace_base_image_supports_undo_and_redo() -> None:
    """Verify replace_base_image updates Layer 0 in-place and records an undoable snapshot."""
    controller = DocumentController()
    original = _make_base_image(bg_bgr=(240, 240, 240))
    replaced = _make_base_image(bg_bgr=(120, 180, 220), fg_rect=None)

    controller.start_new_document(original)
    assert controller.can_undo is False

    updated_doc = controller.replace_base_image(replaced)
    assert updated_doc.base_image == replaced
    assert controller.can_undo is True
    assert controller.can_redo is False

    undone = controller.undo()
    assert undone is not None
    assert undone.base_image == original
    assert controller.can_redo is True

    redone = controller.redo()
    assert redone is not None
    assert redone.base_image == replaced
