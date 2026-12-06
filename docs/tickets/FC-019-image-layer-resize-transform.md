# [FC-019] Interactive Resize / Transform Handles for Image Layers

| Field | Value |
| :--- | :--- |
| **Ticket ID** | `FC-019` |
| **Type** | Feature / Layer Transform |
| **Epic / Phase** | Phase 5 — Photoshop-like Layer & Editing Workflows |
| **Methodology** | Agile SCRUM (Sprint 6) |
| **Status** | `DONE` (Released in `v0.1.0` on `develop`) |
| **Target Branch** | `develop` |
| **Priority** | High (Essential companion to FC-018: scale imported/copied images to fit the composition) |

---

## 1. Objective

Allow the user to interactively **resize any image layer** (inserted via `Insert Image` or created via `Layer via copy`) directly on the canvas by dragging corner or edge handles in **Move** mode — smoothly, non-destructively, with crisp cursor feedback and single-step Undo/Redo (`Ctrl+Z` / `Ctrl+Y`).

---

## 2. User Flow

1. User selects the **Move** tool (`CanvasTool.MOVE`) and clicks any image layer (`ImageObject`) on the canvas (or inserts an image via `FC-018`, which auto-selects it in Move mode).
2. A dashed blue selection border with **8 resize handles** (4 corners + 4 edge midpoints) appears around the image.
3. Hovering over a handle changes the cursor to the matching directional resize cursor (`↖↘`, `↗↙`, `↕`, `↔`); hovering inside the image shows the Move (`✥`) cursor.
4. User left-drags any handle:
   - The opposite corner/edge stays anchored in place while the image scales smoothly in real time.
   - **Corner handles:** preserve aspect ratio by default (holding `Shift` allows free resize) — *see Open Decision #2*.
   - **Edge midpoint handles:** resize width or height independently along that axis.
   - Minimum size is clamped (e.g. `16 × 16` logical px) so the image cannot invert or vanish.
5. On mouse release:
   - Both the new `position` and new `(width, height)` are committed to `CanvasDocument` as a **single atomic Undo snapshot**.
   - Status bar confirms: e.g. `Resized image (240 x 135 px)`.
6. Pressing `Ctrl+Z` restores the exact prior size and position in one step; `Ctrl+Y` reapplies it. Flattening/export (`Ctrl+C` / `Ctrl+S`) renders the resized image cleanly with no handles or selection outlines.

---

## 3. Architectural Approach (KIS + SOLID)

### 3.1 Non-Destructive Display Size on `ImageObject` *(Recommended — see Open Decision #1)*
Keep `ImageObject.image` as the original high-resolution `BaseImage`, and store optional logical display dimensions:

- Extend `ImageObject` in `src/finecut/domain/models.py`:
  - `display_width: float | None = None`
  - `display_height: float | None = None`
  - Properties `effective_width -> float` and `effective_height -> float` (defaulting to `image.width / image.device_pixel_ratio` and `image.height / image.device_pixel_ratio`).
  - Method `resized_to(new_position: Point, display_width: float, display_height: float) -> ImageObject`.
- Add `CanvasDocument.resize_image_object(object_id: str, new_position: Point, width: float, height: float) -> CanvasDocument`.
- Add `DocumentController.resize_image_object(...)` recording **one** Undo snapshot (skipped if position & size did not change).
- **Why non-destructive beats raster resampling on release:**
  - Shrinking an image and later enlarging it back stays **100% razor-sharp** (zero generational blur).
  - Live drag rendering runs at 60 FPS via `QPainter.drawPixmap(target_rect, pixmap)` with `SmoothPixmapTransform`.
  - Undo snapshots store two floats instead of re-encoding a PNG every time.
  - `Remove Content` (`FC-017`) stays compatible by mapping the selection rect from display coordinates to source image coordinates via simple `(src_w / display_w, src_h / display_h)` scaling.

### 3.2 Interactive Handles in `ImageGraphicsItem` (`src/finecut/ui/items/image_item.py`)
- Convert `ImageGraphicsItem` to draw its pixmap into `QRectF(0.0, 0.0, self._display_width, self._display_height)` with `SmoothPixmapTransform`.
- **Ghost-trail-safe `boundingRect()`:** Expand `boundingRect()` by `HANDLE_HALF_SIZE_PX + 2.0` (e.g. 6 px) around the image rect so all 8 handles and the dashed outline stay strictly inside `boundingRect()`, and call `self.prepareGeometryChange()` before mutating dimensions during live drag.
- **Hit-testing & drag state:**
  - 8 handle rects (`top-left`, `top`, `top-right`, `right`, `bottom-right`, `bottom`, `bottom-left`, `left`) with generous hit padding (e.g., 10×10 px hit zone for 8×8 px visual squares).
  - Hover events (`setAcceptHoverEvents(enabled)`) update the cursor when Move mode is active.
  - If `mousePressEvent` hits a handle while selected in Move mode, enter resize drag (recording anchor point, initial rect, and aspect ratio) instead of `QGraphicsItem` move drag; on `mouseReleaseEvent`, invoke `on_resized(image_id, new_pos, new_w, new_h)`.
  - If `mousePressEvent` hits the interior, keep existing Move drag behavior untouched.

### 3.3 Scene & Main Window Wiring
- `BlueprintCanvasScene`: add `image_resized = Signal(str, object, float, float)` (`object_id`, `Point`, `width`, `height`) and pass `on_resized` callback to `ImageGraphicsItem`.
- `FinecutMainWindow`: connect `image_resized` to `_on_image_resized(...)` -> calls `document_controller.resize_image_object(...)`, syncs history buttons, and updates status bar.
- Also update `_intersect_image_object` / `_on_remove_content_requested` in `main_window.py` to use `effective_width` / `effective_height` and map into source image coordinates if an image layer has been resized.

---

## 4. Planned Scope

### In Scope
- Non-destructive `display_width` / `display_height` on `ImageObject` + `CanvasDocument.resize_image_object` + `DocumentController.resize_image_object`.
- 8 interactive resize handles (4 corners + 4 edges) on selected `ImageGraphicsItem` in Move mode with directional hover cursors.
- Smooth live resizing with anchored opposite edge/corner and minimum size clamping (`16 × 16` px).
- Single-step Undo/Redo (`Ctrl+Z` / `Ctrl+Y`) and clean flattened export (`Ctrl+C` / `Ctrl+S`).
- Compatibility with `Remove Content` on resized image layers.
- Automated unit & UI tests (`tests/unit/test_domain_models.py`, `tests/unit/test_document_controller.py`, `tests/ui/test_image_resize.py`).

### Out of Scope (Deferred)
- Rotation handle / arbitrary angle transforms.
- Flip horizontal / vertical.
- Resizing freehand strokes (`StrokeObject`) or text (`TextObject`).

---

## 5. Planned Files to Create / Update

```text
finecut/
├── docs/
│   └── tickets/
│       └── FC-019-image-layer-resize-transform.md       (this ticket)
├── src/
│   └── finecut/
│       ├── domain/
│       │   └── models.py                                (ImageObject display_width/height, resized_to, CanvasDocument.resize_image_object)
│       ├── application/
│       │   └── document_controller.py                   (resize_image_object with atomic undo snapshot)
│       └── ui/
│           ├── items/
│           │   └── image_item.py                        (8 resize handles, hover cursors, live drag, ghost-safe boundingRect)
│           ├── canvas_scene.py                          (image_resized signal wiring)
│           └── main_window.py                           (_on_image_resized + Remove Content scale mapping)
└── tests/
    ├── unit/
    │   ├── test_domain_models.py                        (ImageObject resize invariants)
    │   └── test_document_controller.py                  (resize_image_object + undo/redo)
    └── ui/
        └── test_image_resize.py                         (new: handle drag, aspect ratio, anchor, undo/redo, export)
```

---

## 6. Resolved Design Decisions

1. **Resize storage model:** **Option A — Non-destructive `display_width` / `display_height` on `ImageObject`** (preserves full-res source pixels, 60 FPS live drag, tiny Undo snapshots).
2. **Corner-handle aspect ratio:** **Option A — Preserve aspect ratio by default** on corner drag; hold `Shift` for free non-proportional resize.
3. **Handle set:** **Option A — 8 handles** (4 corners + 4 edge midpoints).

---

## 7. Acceptance Criteria

- [x] Selecting an image layer in Move mode renders a dashed outline with resize handles and directional hover cursors.
- [x] Dragging any handle smoothly resizes the image while keeping the opposite corner/edge anchored and clamping to a minimum size (`16 × 16` px).
- [x] Resizing leaves no ghost trails on the canvas viewport.
- [x] Releasing the handle commits a single atomic Undo snapshot (`Ctrl+Z` restores prior size & position; `Ctrl+Y` reapplies).
- [x] Export (`Ctrl+C` / `Ctrl+S`) renders the resized image crisply without handles or selection outlines.
- [x] `Remove Content` continues to work accurately on resized image layers.
- [x] `ruff check src tests`, `mypy src tests`, and `pytest` all pass with zero errors.
