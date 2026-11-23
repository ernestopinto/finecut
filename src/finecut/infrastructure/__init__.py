"""Infrastructure adapters for screen capture, clipboard, and file export."""

from finecut.infrastructure.content_remover import OpenCvContentRemover
from finecut.infrastructure.export_adapters import (
    QtClipboardAdapter,
    QtFileImageExporter,
)
from finecut.infrastructure.image_loader import (
    IMAGE_FILE_DIALOG_FILTER,
    SUPPORTED_IMAGE_EXTENSIONS,
    QtFileImageLoader,
    fit_image_within_bounds,
)
from finecut.infrastructure.screen_capturer import (
    QtScreenCapturer,
    base_image_to_pixmap,
    crop_base_image,
    pixmap_to_base_image,
)

__all__ = [
    "IMAGE_FILE_DIALOG_FILTER",
    "SUPPORTED_IMAGE_EXTENSIONS",
    "OpenCvContentRemover",
    "QtClipboardAdapter",
    "QtFileImageExporter",
    "QtFileImageLoader",
    "QtScreenCapturer",
    "base_image_to_pixmap",
    "crop_base_image",
    "fit_image_within_bounds",
    "pixmap_to_base_image",
]
