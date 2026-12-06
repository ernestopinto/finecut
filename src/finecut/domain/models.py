"""Core domain value objects, movable canvas objects, layers, and document aggregate."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum


class StrokeColor(StrEnum):
    """Classic 20-color swatch palette (2 rows x 10 columns) for drawing and text annotations."""

    # Row 1: Primary / vivid colors
    BLACK = "#000000"
    GRAY = "#7F7F7F"
    DARK_RED = "#880015"
    RED = "#E53935"
    ORANGE = "#FF7F27"
    YELLOW = "#FFF200"
    GREEN = "#22B14C"
    TURQUOISE = "#00A2E8"
    BLUE = "#1E88E5"
    PURPLE = "#A349A4"

    # Row 2: Light / pastel colors
    WHITE = "#FFFFFF"
    LIGHT_GRAY = "#C3C3C3"
    BROWN = "#B97A57"
    ROSE = "#FFAEC9"
    GOLD = "#FFC90E"
    LIGHT_YELLOW = "#EFE4B0"
    LIME = "#B5E61D"
    LIGHT_TURQUOISE = "#99D9EA"
    BLUE_GRAY = "#7092BE"
    LAVENDER = "#C8BFE7"

    @property
    def display_name(self) -> str:
        """Return a human-readable color label (e.g., 'Dark Red')."""
        return self.name.replace("_", " ").title()


class FontFamily(StrEnum):
    """Allowed font families for text annotations."""

    ARIAL = "Arial"
    TIMES_NEW_ROMAN = "Times New Roman"
    BOOK_ANTIQUA = "Book Antiqua"
    COURIER = "Courier"


class CanvasTool(StrEnum):
    """Active canvas interaction tool mode."""

    MOVE = "move"
    AREA_SELECT = "area_select"
    DRAW = "draw"
    TEXT = "text"


@dataclass(frozen=True, slots=True)
class Point:
    """Immutable 2D canvas coordinate."""

    x: float
    y: float

    def translated(self, dx: float, dy: float) -> Point:
        """Return a new Point shifted by (dx, dy)."""
        return Point(self.x + dx, self.y + dy)


@dataclass(frozen=True, slots=True)
class Rect:
    """Immutable rectangular screen region in pixel coordinates."""

    x: int
    y: int
    width: int
    height: int

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("Rect width and height must be positive integers.")


@dataclass(frozen=True, slots=True)
class BaseImage:
    """Immutable cropped base screenshot decoupled from UI frameworks."""

    width: int
    height: int
    png_bytes: bytes
    device_pixel_ratio: float = 1.0

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("BaseImage width and height must be positive integers.")
        if not self.png_bytes:
            raise ValueError("BaseImage png_bytes cannot be empty.")
        if self.device_pixel_ratio <= 0.0:
            raise ValueError("BaseImage device_pixel_ratio must be positive.")


@dataclass(frozen=True, slots=True)
class StrokeObject:
    """Independent movable freehand drawing object on the canvas."""

    id: str
    points: tuple[Point, ...]
    color: StrokeColor
    stroke_width: float = 3.0
    position: Point = Point(0.0, 0.0)
    z_index: int = 0

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("StrokeObject id cannot be empty.")
        if not self.points:
            raise ValueError("StrokeObject must contain at least one point.")
        if self.stroke_width <= 0.0:
            raise ValueError("StrokeObject stroke_width must be positive.")

    def moved_to(self, new_position: Point) -> StrokeObject:
        """Return a new StrokeObject repositioned to new_position."""
        return replace(self, position=new_position)

    def with_z_index(self, z_index: int) -> StrokeObject:
        """Return a new StrokeObject with an updated z_index."""
        return replace(self, z_index=z_index)


@dataclass(frozen=True, slots=True)
class TextObject:
    """Independent movable text annotation object committed via Enter."""

    id: str
    text: str
    font_family: FontFamily
    position: Point
    color: StrokeColor = StrokeColor.RED
    font_size: int = 16
    z_index: int = 0

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("TextObject id cannot be empty.")
        if not self.text.strip():
            raise ValueError("TextObject text cannot be empty or whitespace.")
        if self.font_size <= 0:
            raise ValueError("TextObject font_size must be positive.")

    def moved_to(self, new_position: Point) -> TextObject:
        """Return a new TextObject repositioned to new_position."""
        return replace(self, position=new_position)

    def with_z_index(self, z_index: int) -> TextObject:
        """Return a new TextObject with an updated z_index."""
        return replace(self, z_index=z_index)


@dataclass(frozen=True, slots=True)
class ImageObject:
    """Independent movable/resizable raster layer object on the canvas."""

    id: str
    image: BaseImage
    position: Point = Point(0.0, 0.0)
    z_index: int = 0
    display_width: float | None = None
    display_height: float | None = None

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("ImageObject id cannot be empty.")
        if self.display_width is not None and self.display_width <= 0.0:
            raise ValueError("ImageObject display_width must be positive.")
        if self.display_height is not None and self.display_height <= 0.0:
            raise ValueError("ImageObject display_height must be positive.")

    @property
    def effective_width(self) -> float:
        """Return rendered logical width in scene pixels."""
        if self.display_width is not None:
            return self.display_width
        return self.image.width / self.image.device_pixel_ratio

    @property
    def effective_height(self) -> float:
        """Return rendered logical height in scene pixels."""
        if self.display_height is not None:
            return self.display_height
        return self.image.height / self.image.device_pixel_ratio

    def moved_to(self, new_position: Point) -> ImageObject:
        """Return a new ImageObject repositioned to new_position."""
        return replace(self, position=new_position)

    def with_z_index(self, z_index: int) -> ImageObject:
        """Return a new ImageObject with an updated z_index."""
        return replace(self, z_index=z_index)

    def with_image(self, new_image: BaseImage) -> ImageObject:
        """Return a new ImageObject with its raster image replaced."""
        return replace(self, image=new_image)

    def resized_to(
        self,
        new_position: Point,
        display_width: float,
        display_height: float,
    ) -> ImageObject:
        """Return a new ImageObject with updated position and non-destructive display size."""
        return replace(
            self,
            position=new_position,
            display_width=display_width,
            display_height=display_height,
        )


type CanvasObject = StrokeObject | TextObject | ImageObject


@dataclass(frozen=True, slots=True)
class Layer:
    """Ordered container of canvas objects (Photoshop-ready layer abstraction)."""

    id: str
    name: str
    objects: tuple[CanvasObject, ...] = ()
    visible: bool = True
    locked: bool = False

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("Layer id cannot be empty.")
        if not self.name.strip():
            raise ValueError("Layer name cannot be empty.")


BASE_LAYER_ID = "layer-1"
BASE_LAYER_NAME = "Base Image"


@dataclass(frozen=True, slots=True)
class CanvasDocument:
    """Root aggregate holding the cropped base image and ordered annotation layers."""

    base_image: BaseImage
    layers: tuple[Layer, ...]
    active_layer_id: str

    def __post_init__(self) -> None:
        if not self.layers:
            raise ValueError("CanvasDocument must contain at least one layer.")
        if not any(layer.id == self.active_layer_id for layer in self.layers):
            raise ValueError(f"active_layer_id '{self.active_layer_id}' not found in layers.")

    @classmethod
    def from_base_image(
        cls,
        base_image: BaseImage,
        default_layer_id: str = BASE_LAYER_ID,
        default_layer_name: str = BASE_LAYER_NAME,
    ) -> CanvasDocument:
        """Create a fresh document from a captured screen crop with a single Base Image layer."""
        default_layer = Layer(id=default_layer_id, name=default_layer_name)
        return cls(
            base_image=base_image,
            layers=(default_layer,),
            active_layer_id=default_layer.id,
        )

    def add_object(self, obj: CanvasObject) -> CanvasDocument:
        """Add a stroke or text object to the active layer with an ordered z_index."""
        next_z = (
            max((item.z_index for layer in self.layers for item in layer.objects), default=0) + 1
        )
        assigned_obj = obj.with_z_index(next_z) if obj.z_index <= 0 else obj

        updated_layers: list[Layer] = []
        for layer in self.layers:
            if layer.id == self.active_layer_id:
                if layer.locked:
                    raise ValueError("Cannot add object to a locked layer.")
                updated_layers.append(replace(layer, objects=(*layer.objects, assigned_obj)))
            else:
                updated_layers.append(layer)

        return replace(self, layers=tuple(updated_layers))

    def add_layer_with_object(
        self,
        obj: CanvasObject,
        layer_name: str | None = None,
    ) -> tuple[CanvasDocument, Layer]:
        """Append a new Layer (Layer N+1) on top containing obj and make it the active layer."""
        next_z = (
            max((item.z_index for layer in self.layers for item in layer.objects), default=0) + 1
        )
        assigned_obj = obj.with_z_index(next_z) if obj.z_index <= 0 else obj

        existing_ids = {layer.id for layer in self.layers}
        next_num = len(self.layers) + 1
        while f"layer-{next_num}" in existing_ids:
            next_num += 1

        new_layer = Layer(
            id=f"layer-{next_num}",
            name=layer_name.strip() if layer_name and layer_name.strip() else f"Layer {next_num}",
            objects=(assigned_obj,),
        )
        updated_doc = replace(
            self,
            layers=(*self.layers, new_layer),
            active_layer_id=new_layer.id,
        )
        return updated_doc, new_layer

    def move_object(self, object_id: str, new_position: Point) -> CanvasDocument:
        """Return a new CanvasDocument with the target object moved to new_position."""
        found = False
        updated_layers: list[Layer] = []

        for layer in self.layers:
            new_objects: list[CanvasObject] = []
            for item in layer.objects:
                if item.id == object_id:
                    if layer.locked:
                        raise ValueError("Cannot move object on a locked layer.")
                    new_objects.append(item.moved_to(new_position))
                    found = True
                else:
                    new_objects.append(item)
            updated_layers.append(replace(layer, objects=tuple(new_objects)))

        if not found:
            raise KeyError(f"Canvas object '{object_id}' not found.")

        return replace(self, layers=tuple(updated_layers))

    def remove_object(self, object_id: str) -> CanvasDocument:
        """Return a new CanvasDocument with the target object removed."""
        found = False
        updated_layers: list[Layer] = []

        for layer in self.layers:
            new_objects: list[CanvasObject] = []
            for item in layer.objects:
                if item.id == object_id:
                    if layer.locked:
                        raise ValueError("Cannot remove object from a locked layer.")
                    found = True
                else:
                    new_objects.append(item)
            updated_layers.append(replace(layer, objects=tuple(new_objects)))

        if not found:
            raise KeyError(f"Canvas object '{object_id}' not found.")

        return replace(self, layers=tuple(updated_layers))

    def visible_objects(self) -> tuple[CanvasObject, ...]:
        """Return all objects from visible layers ordered by layer stack and z_index."""
        result: list[CanvasObject] = []
        for layer in self.layers:
            if layer.visible:
                sorted_layer_objs = sorted(layer.objects, key=lambda item: item.z_index)
                result.extend(sorted_layer_objs)
        return tuple(result)

    def with_base_image(self, new_base_image: BaseImage) -> CanvasDocument:
        """Return a new CanvasDocument with base_image replaced by new_base_image."""
        return replace(self, base_image=new_base_image)

    def replace_image_object(self, object_id: str, new_image: BaseImage) -> CanvasDocument:
        """Return a new CanvasDocument with the target ImageObject's raster image replaced."""
        found = False
        updated_layers: list[Layer] = []
        for layer in self.layers:
            new_objects: list[CanvasObject] = []
            for item in layer.objects:
                if isinstance(item, ImageObject) and item.id == object_id:
                    if layer.locked:
                        raise ValueError("Cannot edit object on a locked layer.")
                    new_objects.append(item.with_image(new_image))
                    found = True
                else:
                    new_objects.append(item)
            updated_layers.append(replace(layer, objects=tuple(new_objects)))

        if not found:
            raise KeyError(f"Image object '{object_id}' not found.")

        return replace(self, layers=tuple(updated_layers))

    def resize_image_object(
        self,
        object_id: str,
        new_position: Point,
        display_width: float,
        display_height: float,
    ) -> CanvasDocument:
        """Return a new CanvasDocument with the target ImageObject resized and repositioned."""
        found = False
        updated_layers: list[Layer] = []
        for layer in self.layers:
            new_objects: list[CanvasObject] = []
            for item in layer.objects:
                if isinstance(item, ImageObject) and item.id == object_id:
                    if layer.locked:
                        raise ValueError("Cannot resize object on a locked layer.")
                    new_objects.append(item.resized_to(new_position, display_width, display_height))
                    found = True
                else:
                    new_objects.append(item)
            updated_layers.append(replace(layer, objects=tuple(new_objects)))

        if not found:
            raise KeyError(f"Image object '{object_id}' not found.")

        return replace(self, layers=tuple(updated_layers))

    def toggle_layer_visibility(self, layer_id: str) -> CanvasDocument:
        """Return a new CanvasDocument with the target layer's visibility flipped."""
        if layer_id == self.layers[0].id:
            raise ValueError("Cannot hide the Base Image layer.")

        found = False
        updated_layers: list[Layer] = []
        for layer in self.layers:
            if layer.id == layer_id:
                updated_layers.append(replace(layer, visible=not layer.visible))
                found = True
            else:
                updated_layers.append(layer)

        if not found:
            raise KeyError(f"Layer '{layer_id}' not found.")

        return replace(self, layers=tuple(updated_layers))

    def remove_layer(self, layer_id: str) -> CanvasDocument:
        """Remove the target layer; if it was the last layer, keep a fresh empty Base Image."""
        remaining = [layer for layer in self.layers if layer.id != layer_id]
        if len(remaining) == len(self.layers):
            raise KeyError(f"Layer '{layer_id}' not found.")

        if not remaining:
            fallback = Layer(id=BASE_LAYER_ID, name=BASE_LAYER_NAME)
            return replace(self, layers=(fallback,), active_layer_id=fallback.id)

        next_active = (
            self.active_layer_id
            if any(layer.id == self.active_layer_id for layer in remaining)
            else remaining[-1].id
        )
        return replace(self, layers=tuple(remaining), active_layer_id=next_active)

    def set_active_layer(self, layer_id: str) -> CanvasDocument:
        """Return a new CanvasDocument with active_layer_id updated to layer_id."""
        if not any(layer.id == layer_id for layer in self.layers):
            raise KeyError(f"Layer '{layer_id}' not found.")
        return replace(self, active_layer_id=layer_id)
