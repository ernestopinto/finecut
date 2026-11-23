"""Qt-based flat raster image loader adapter implementing the ImageLoader port."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImageReader, QPixmap

from finecut.domain.models import BaseImage
from finecut.infrastructure.screen_capturer import base_image_to_pixmap, pixmap_to_base_image

SUPPORTED_IMAGE_EXTENSIONS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp"})
EXCLUDED_IMAGE_EXTENSIONS: frozenset[str] = frozenset({".psd", ".tif", ".tiff", ".gif"})
IMAGE_FILE_DIALOG_FILTER = "Images (*.png *.jpg *.jpeg *.webp *.bmp)"


def fit_image_within_bounds(image: BaseImage, max_width: int, max_height: int) -> BaseImage:
    """Scale down an image preserving aspect ratio only if it exceeds (max_width, max_height)."""
    logical_w = max(1, round(image.width / image.device_pixel_ratio))
    logical_h = max(1, round(image.height / image.device_pixel_ratio))
    if logical_w <= max_width and logical_h <= max_height:
        return image

    pixmap = base_image_to_pixmap(image)
    scaled = pixmap.scaled(
        max(1, max_width),
        max(1, max_height),
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    scaled.setDevicePixelRatio(1.0)
    return pixmap_to_base_image(scaled)


class QtFileImageLoader:
    """Infrastructure adapter that validates and decodes flat raster image files via Qt."""

    def load_image(self, file_path: Path) -> BaseImage:
        """Validate extension and decode a flat raster image into an immutable BaseImage."""
        suffix = file_path.suffix.lower()
        if suffix in EXCLUDED_IMAGE_EXTENSIONS:
            raise ValueError(
                f"Unsupported layered or animated format '{suffix}'. "
                "Please choose a PNG, JPG, WebP, or BMP image."
            )
        if suffix not in SUPPORTED_IMAGE_EXTENSIONS:
            raise ValueError(
                f"Unsupported image format '{suffix or '(none)'}'. "
                "Supported formats: PNG, JPG, JPEG, WebP, BMP."
            )
        if not file_path.is_file():
            raise FileNotFoundError(f"Image file not found: {file_path}")

        reader = QImageReader(str(file_path))
        reader.setAutoTransform(True)
        qimage = reader.read()
        if qimage.isNull() or qimage.width() <= 0 or qimage.height() <= 0:
            error_detail = reader.errorString() or "Unreadable or corrupted image file."
            raise ValueError(f"Failed to load image '{file_path.name}': {error_detail}")

        pixmap = QPixmap.fromImage(qimage)
        pixmap.setDevicePixelRatio(1.0)
        return pixmap_to_base_image(pixmap)
