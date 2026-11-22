# [FC-014] Area Selection Marquee & "Layer via Copy" Object Layers

| Field | Value |
| :--- | :--- |
| **Ticket ID** | `FC-014` |
| **Type** | Feature / Layer System (Simplified Phase 5) |
| **Epic / Phase** | Phase 5 — Photoshop-like Layer System |
| **Methodology** | Agile SCRUM (Sprint 5) |
| **Status** | `DONE` (Committed on `develop`) |
| **Target Branch** | `develop` |
| **Priority** | High (Core UI-blueprinting workflow: duplicate/reposition captured UI regions) |

---

## 1. Objective

Enable the user to select any rectangular region on the canvas using the **Area Selection** tool, right-click the selection, and choose **`Layer via copy`** to lift that region into a new independent, movable image layer (`Layer N+1`) stacked on top of the canvas.

This delivers the highest-value Photoshop layer workflow for rapid UI blueprinting while keeping the UI and codebase simple (KIS) — no heavy sidebar or layer-management boilerplate required in this ticket.

---

## 2. User Flow

1. User activates the **Area Selection** tool (`CanvasTool.AREA_SELECT`) from the toolbar.
2. User left-clicks and drags on the canvas to define a rectangular selection marquee (clamped to the canvas bounds).
   - Pressing `Esc`, switching tools, or starting a new drag clears/replaces the active selection.
3. User **right-clicks** the active selection.
4. A context menu appears with the action: **`Layer via copy`**.
5. User clicks **`Layer via copy`**:
   - Finecut captures the selected region as a crisp bitmap (preserving HiDPI `device_pixel_ratio`).
   - Finecut creates a new `Layer` (`Layer N+1`, e.g., `Layer 2`, `Layer 3`, ...) stacked above all existing layers, containing a new movable `ImageObject` positioned at the selection's top-left corner `(x, y)`.
   - The selection marquee is cleared, and the new layer object is immediately rendered on top of the canvas and ready to drag, reposition, delete (`Del`), undo (`Ctrl+Z`), redo (`Ctrl+Y`), and flatten/export (`Ctrl+C` / `Ctrl+S`).
   - Status bar confirms: e.g. `Created Layer 2 via copy (180 x 96 px)`.

---

## 3. Scope

### In Scope
1. **Domain Layer & Object Model (`src/finecut/domain/models.py`)**:
   - Add immutable `ImageObject` dataclass (`id`, `image: BaseImage`, `position: Point`, `z_index: int = 0`) with `moved_to()` and `with_z_index()` methods matching `StrokeObject` and `TextObject`.
   - Extend `CanvasObject = StrokeObject | TextObject | ImageObject`.
   - Add `CanvasDocument.add_layer_with_object(obj: CanvasObject, layer_name: str | None = None) -> tuple[CanvasDocument, Layer]` (or `add_layer(...)`):
     - Appends a new `Layer` (`id="layer-<n>"`, `name="Layer <n>"` where `n = len(layers) + 1`, or next unused index) on top of `self.layers`, assigns the next `z_index` to `obj`, and sets `active_layer_id` to the new layer.
2. **Application Controller (`src/finecut/application/document_controller.py`)**:
   - Add `add_image_layer(image: BaseImage, position: Point) -> tuple[Layer, ImageObject]`:
     - Creates `ImageObject(id=f"image-{uuid4().hex[:8]}", image=image, position=position)`.
     - Calls `CanvasDocument.add_layer_with_object(...)` and records an Undo snapshot (`_record_snapshot(previous)`).
     - Existing `move_object`, `remove_object`, `undo`, and `redo` automatically support `ImageObject` with zero duplication.
3. **Interactive Image Layer Graphics Item (`src/finecut/ui/items/image_item.py`)**:
   - New `ImageGraphicsItem(QGraphicsPixmapItem)` representing a copied layer cutout on the scene:
     - Renders `base_image_to_pixmap(image_obj.image)` at `image_obj.position` with `z_index`.
     - Movable and selectable (`ItemIsMovable`, `ItemIsSelectable`, `SizeAllCursor`), enforcing single-object selection and reporting drag completion via `on_moved(object_id, new_position)` (matching `TextGraphicsItem`).
     - Draws a subtle dashed blue selection outline when selected so the copied region is visually distinguishable from the identical background pixels underneath until dragged away.
4. **Area Selection Marquee & Context Menu (`src/finecut/ui/canvas_scene.py`, `src/finecut/ui/main_window.py`)**:
   - In `BlueprintCanvasScene`:
     - When `active_tool == CanvasTool.AREA_SELECT`, left-click + drag on empty canvas draws a live rectangular selection overlay (`QGraphicsRectItem` at `PREVIEW_STROKE_Z_VALUE`, high-contrast dashed border + subtle translucent blue fill, clamped to `sceneRect()`).
     - Ignore tiny accidental clicks below a minimum size threshold (e.g., `< 4 x 4` logical px).
     - Clear selection marquee on `Esc`, tool switch, new drag, document reload, or before `render_flattened_image()`.
     - Handle `contextMenuEvent` when an active selection exists and the right-click lands inside the selection rectangle: show a `QMenu` with **`Layer via copy`**; when triggered, capture the selected region into a `BaseImage` and emit `layer_via_copy_requested(image: BaseImage, position: Point)`.
     - Render `ImageObject` items in `set_document()`, include them in `selected_object_ids()`, `_select_exclusively()`, and hit-testing so they can be dragged and deleted cleanly.
   - In `FinecutMainWindow`:
     - Connect `canvas_scene.layer_via_copy_requested` to `_on_layer_via_copy_requested`: calls `document_controller.add_image_layer(...)`, adds the `ImageGraphicsItem` to the scene, selects it so the user sees the new layer immediately, syncs Undo/Redo buttons, and updates the status bar.
5. **Automated Unit & UI Tests**:
   - `tests/unit/test_domain_models.py` & `tests/unit/test_document_controller.py`:
     - `ImageObject` validation/immutability, `CanvasDocument.add_layer_with_object` (`Layer N+1` naming and z-ordering), `DocumentController.add_image_layer`, move, delete, and Undo/Redo round-trips.
   - `tests/ui/test_area_selection_layer_copy.py`:
     - Drag-selecting a region in `CanvasTool.AREA_SELECT` mode.
     - Triggering `Layer via copy` creates `Layer 2` (`Layer N+1`) with an `ImageGraphicsItem` at the exact selection origin.
     - Moving, deleting, undoing/redoing, and flattening/exporting the copied layer.
     - Pressing `Esc` or switching tools clears the selection marquee.

### Out of Scope (Deferred)
- Collapsible **Layers Panel** sidebar UI (visibility eye, lock, rename, drag-reorder list) — deferred to `FC-015` if needed later.
- `Layer via cut` (clearing/filling the background hole) — can be added later if desired.
- Resizing/rotating copied image layers.

---

## 4. Technical Design & Architecture Notes (KIS + SOLID)

- **Clean Domain Extension (OCP)**:
  - `ImageObject` follows the exact same frozen dataclass contract (`id`, `position`, `z_index`, `moved_to`, `with_z_index`) as `StrokeObject` and `TextObject`.
  - `CanvasDocument` already holds `layers: tuple[Layer, ...]` and `visible_objects()`, so adding a new `Layer` (`Layer N+1`) requires no rewrite of history, flattening, or existing tools.
- **HiDPI-Safe Region Extraction**:
  - Scene coordinates are in logical (device-independent) pixels while `BaseImage` stores physical pixels + `device_pixel_ratio`.
  - Extracting the selected `QRectF` scales the output `QPixmap` by `device_pixel_ratio` and renders cleanly (temporarily hiding the selection marquee and selection outlines) so the copied layer is pixel-sharp on 100%, 125%, 150%, and 200% Windows displays.
- **Zero Impact on Existing Tools**:
  - `CanvasTool.DRAW` and `CanvasTool.TEXT` keep their exact current behavior.

---

## 5. Planned Files to Create / Update

```text
finecut/
├── docs/
│   └── tickets/
│       └── FC-014-area-selection-and-layer-via-copy.md       (this ticket)
├── src/
│   └── finecut/
│       ├── domain/
│       │   ├── __init__.py                                  (export ImageObject)
│       │   └── models.py                                    (add ImageObject, CanvasDocument.add_layer_with_object)
│       ├── application/
│       │   └── document_controller.py                       (add add_image_layer)
│       └── ui/
│           ├── items/
│           │   └── image_item.py                            (new: ImageGraphicsItem)
│           ├── canvas_scene.py                              (selection marquee, right-click menu, ImageGraphicsItem wiring)
│           └── main_window.py                               (handle layer_via_copy_requested signal)
└── tests/
    ├── unit/
    │   ├── test_domain_models.py                            (add ImageObject & layer creation tests)
    │   └── test_document_controller.py                      (add add_image_layer & undo/redo tests)
    └── ui/
        └── test_area_selection_layer_copy.py                (new: end-to-end selection + Layer via copy tests)
```

---

## 6. Resolved Design Decisions

1. **Copy Source:** Copy **only from the original base screenshot** (`CanvasDocument.base_image` via `crop_base_image`), keeping pixel extraction crisp and deterministic.
2. **Immediate Drag Behavior After Copy:** Once `Layer via copy` creates `Layer N+1`, the new `ImageGraphicsItem` is **pre-selected** (dashed blue outline) and **immediately draggable on single left-drag**.
3. **Dragging in `Area Selection` Mode:** When an `ImageObject` layer is already selected, left-dragging on it **moves that layer**; dragging elsewhere starts a new area selection marquee (a simple click without drag on an unselected `ImageObject` re-selects it).
4. **Right-Click Target:** The context menu (`Layer via copy`) appears **only when right-clicking inside the active selection marquee**.

---

## 7. Acceptance Criteria

- [ ] With `Area Selection` active, left-dragging on the canvas renders a crisp rectangular selection marquee clamped to the image bounds; `Esc` or switching tools clears it.
- [ ] Right-clicking inside an active selection opens a context menu containing **`Layer via copy`**.
- [ ] Clicking **`Layer via copy`** creates a new `Layer` (`Layer N+1`) on top of the document with an independent `ImageObject` matching the selected region's pixels and position.
- [ ] The new layer object renders cleanly on top of the canvas (preserving HiDPI sharpness), can be dragged to a new position, deleted with `Del`/Trash, undone/redone with `Ctrl+Z`/`Ctrl+Y`, and exported cleanly via `Ctrl+C` / `Ctrl+S`.
- [ ] `ruff check src tests`, `ruff format --check src tests`, `mypy src tests`, and `pytest` all pass with zero errors.
