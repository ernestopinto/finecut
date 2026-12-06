"""Domain port protocols for external adapters (Dependency Inversion Principle)."""

from pathlib import Path
from typing import Protocol

from finecut.domain.models import BaseImage, Rect


class ScreenCapturer(Protocol):
    """Port interface for capturing full screen or a rectangular desktop crop."""

    def capture_full_screen(self) -> BaseImage:
        """Capture the full virtual desktop across connected displays."""

    def capture_region(self, region: Rect) -> BaseImage:
        """Capture a specific rectangular screen region."""


class ClipboardPort(Protocol):
    """Port interface for copying a flattened blueprint image to the system clipboard."""

    def copy_image(self, image: BaseImage) -> None:
        """Copy the flattened blueprint image to the system clipboard."""


class ImageExporter(Protocol):
    """Port interface for exporting a flattened blueprint image to disk."""

    def save_image(self, image: BaseImage, file_path: Path) -> None:
        """Write the flattened blueprint image to disk (PNG or JPEG)."""


class ContentRemover(Protocol):
    """Port interface for content-aware removal of a rectangular region from an image."""

    def remove_content(self, source: BaseImage, region: Rect) -> BaseImage:
        """Fill `region` (logical coords) using surrounding pixels and return the updated image."""


class ImageLoader(Protocol):
    """Port interface for loading a flat raster image file from disk into a BaseImage."""

    def load_image(self, file_path: Path) -> BaseImage:
        """Validate format and decode an image file into an immutable BaseImage."""
