"""Unit tests for QtFileImageLoader format validation, alpha preservation, and auto-fit."""

from pathlib import Path

import pytest
from PySide6.QtGui import QColor, QImage
from pytestqt.qtbot import QtBot

from finecut.infrastructure.image_loader import QtFileImageLoader, fit_image_within_bounds
from finecut.infrastructure.screen_capturer import base_image_to_pixmap


def test_qt_file_image_loader_loads_png_with_alpha_and_jpeg(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Verify valid PNG (with transparency) and JPG images decode cleanly into BaseImage."""
    del qtbot
    loader = QtFileImageLoader()

    png_path = tmp_path / "logo.png"
    qimg = QImage(64, 48, QImage.Format.Format_ARGB32)
    qimg.fill(QColor(0, 0, 0, 0))
    qimg.setPixelColor(10, 10, QColor(30, 136, 229, 255))
    assert qimg.save(str(png_path)) is True

    loaded_png = loader.load_image(png_path)
    assert loaded_png.width == 64
    assert loaded_png.height == 48
    decoded = base_image_to_pixmap(loaded_png).toImage()
    assert decoded.pixelColor(0, 0).alpha() == 0
    assert decoded.pixelColor(10, 10) == QColor(30, 136, 229, 255)

    jpg_path = tmp_path / "photo.jpg"
    jpg_img = QImage(80, 50, QImage.Format.Format_RGB32)
    jpg_img.fill(QColor("#22B14C"))
    assert jpg_img.save(str(jpg_path)) is True

    loaded_jpg = loader.load_image(jpg_path)
    assert loaded_jpg.width == 80
    assert loaded_jpg.height == 50


@pytest.mark.parametrize("ext", [".psd", ".tif", ".tiff", ".gif", ".txt"])
def test_qt_file_image_loader_rejects_layered_animated_and_unknown_formats(
    tmp_path: Path,
    ext: str,
) -> None:
    """Verify .psd, .tif/.tiff, .gif, and unsupported formats are rejected cleanly."""
    loader = QtFileImageLoader()
    bad_file = tmp_path / f"sample{ext}"
    bad_file.write_bytes(b"not-a-supported-image")

    with pytest.raises(ValueError, match="Unsupported"):
        loader.load_image(bad_file)


def test_fit_image_within_bounds_scales_oversized_and_preserves_small(
    qtbot: QtBot,
    tmp_path: Path,
) -> None:
    """Verify oversized images scale down keeping aspect ratio while small ones stay 1:1."""
    del qtbot
    loader = QtFileImageLoader()

    big_path = tmp_path / "big.png"
    big_img = QImage(1000, 500, QImage.Format.Format_ARGB32)
    big_img.fill(QColor("#3B82F6"))
    assert big_img.save(str(big_path)) is True
    big = loader.load_image(big_path)

    fitted = fit_image_within_bounds(big, max_width=400, max_height=400)
    assert fitted.width == 400
    assert fitted.height == 200

    small_fitted = fit_image_within_bounds(fitted, max_width=800, max_height=600)
    assert small_fitted == fitted
