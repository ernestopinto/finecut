# [FC-015] Right-Side Layer Lane (`Layer 0 - bck` to `Layer N`, Visibility & Delete)

| Field | Value |
| :--- | :--- |
| **Ticket ID** | `FC-015` |
| **Type** | Feature / Layer System UI |
| **Epic / Phase** | Phase 5 — Photoshop-like Layer System |
| **Methodology** | Agile SCRUM (Sprint 5) |
| **Status** | `DONE` (Committed on `develop`) |
| **Target Branch** | `develop` |
| **Priority** | High (Makes the layer stack visible and controllable alongside the canvas) |

---

## 1. Objective

Add a clean, dedicated **Layer Lane** docked on the **right side** of the canvas area displaying the stacked layers from **`Layer 0 - bck`** (original captured screenshot) through **`Layer N`** (annotation and `Layer via copy` layers). Each layer entry provides a **visibility toggle (eye icon)** and a **delete button (basket/trash icon)**, fully synchronized with Undo/Redo and flattened export.

---

## 2. User Flow

1. User captures a screen region (`New Snip`). The canvas opens with the **Layer Lane** visible on the right side, showing:
   - `Layer 0 - bck` (the original base screenshot)
   - `Layer 1` (default annotation layer)
2. When the user creates copied regions via `Area Selection -> right-click -> Layer via copy`, `Layer 2`, `Layer 3`, ..., `Layer N` immediately appear stacked in the **Layer Lane**.
3. Clicking a layer's **Eye icon** toggles its visibility on the canvas (and in flattened Copy/Save output), switching between an open-eye and slashed/hidden-eye icon.
4. Clicking a layer's **Basket (Trash) icon** removes that layer and its objects from the canvas (undoable via `Ctrl+Z`).
5. Clicking a layer card selects/activates it as the active layer (and highlights its object if it is a single-object copied layer).

---

## 3. Scope

### In Scope
1. **Domain Model Updates (`src/finecut/domain/models.py`)**:
   - Add `base_image_visible: bool = True` to `CanvasDocument` (default `True`, fully backwards-compatible).
   - Add immutable operations on `CanvasDocument`:
     - `toggle_base_image_visibility() -> CanvasDocument`
     - `toggle_layer_visibility(layer_id: str) -> CanvasDocument`
     - `remove_layer(layer_id: str) -> CanvasDocument` (removes target layer; if no annotation layers would remain, keeps a fresh empty `Layer 1` so drawing/text always has an active target layer).
     - `set_active_layer(layer_id: str) -> CanvasDocument`
2. **Application Controller Updates (`src/finecut/application/document_controller.py`)**:
   - Add Undo/Redo-backed methods:
     - `toggle_base_image_visibility() -> CanvasDocument`
     - `toggle_layer_visibility(layer_id: str) -> CanvasDocument`
     - `remove_layer(layer_id: str) -> CanvasDocument`
     - `set_active_layer(layer_id: str) -> CanvasDocument`
3. **Toolbar / Layer Icons (`src/finecut/ui/toolbar_icons.py`)**:
   - Add `create_eye_open_icon()` and `create_eye_closed_icon()` (matching the existing crisp 24x24 vector icon style).
   - Reuse existing `create_delete_icon()` for the basket/trash button.
4. **Right-Side Layer Lane Widget (`src/finecut/ui/layer_lane.py`)**:
   - New focused `LayerLaneWidget(QWidget)` hosted on the right side of the canvas container (`QHBoxLayout` with `BlueprintCanvasView` on the left and `LayerLaneWidget` on the right, fixed compact width ~200 px, light subtle divider border).
   - Scrollable vertical list of `LayerCardWidget` rows representing `Layer 0 - bck` and `Layer 1 .. Layer N`.
   - Each card includes:
     - Layer preview/label (`Layer 0 - bck`, `Layer 1`, `Layer 2`, ...) with active-layer highlight.
     - Visibility toggle button (Eye open / Eye closed icon).
     - Basket/delete button (Trash icon).
   - Pure presentation component emitting signals (`base_visibility_toggled`, `layer_visibility_toggled(str)`, `layer_delete_requested(str)`, `layer_selected(str)`).
5. **Canvas Scene & Main Window Wiring (`src/finecut/ui/canvas_scene.py`, `src/finecut/ui/main_window.py`)**:
   - In `BlueprintCanvasScene.set_document(document)`:
     - Apply `self._base_pixmap_item.setVisible(document.base_image_visible)`.
     - `document.visible_objects()` already filters out hidden layers automatically.
   - In `FinecutMainWindow`:
     - Mount `canvas_view` + `layer_lane` inside the canvas page of `_central_stack` (keeping the initial placeholder screen clean before first capture).
     - Refresh `layer_lane.set_document(...)` on capture, layer copy, layer visibility toggle, layer deletion, undo, and redo.
     - Account for `layer_lane` width in `_adapt_window_to_image()` so the captured image fits comfortably without unnecessary downscaling.
6. **Automated Unit & UI Tests**:
   - `tests/unit/test_domain_models.py` & `tests/unit/test_document_controller.py`:
     - Base image visibility toggle, layer visibility toggle, layer deletion, active-layer fallback, and Undo/Redo round-trips.
   - `tests/ui/test_layer_lane.py`:
     - Layer Lane displays `Layer 0 - bck` and `Layer 1` after capture, updates to show `Layer 2` after `Layer via copy`.
     - Eye toggle hides/shows `Layer 0 - bck` and `Layer 2` on the canvas and in `render_flattened_image()`.
     - Basket button deletes `Layer 2` and removes its item from the scene; Undo restores it.

### Out of Scope (Deferred)
- Drag-and-drop layer reordering (z-order swapping).
- Inline layer renaming and layer lock toggle.
- Layer opacity / blend modes.

---

## 4. Technical Design & Architecture Notes (KIS + SOLID)

- **Single Responsibility (SRP)**:
  - `LayerLaneWidget` renders layer cards and emits user intent signals only — zero direct mutations of `CanvasDocument` or `QGraphicsScene`.
  - `DocumentController` owns all state mutations and Undo/Redo history.
  - `FinecutMainWindow` wires signals between `LayerLaneWidget`, `DocumentController`, and `BlueprintCanvasScene`.
- **Zero Impact on Flattening Pipeline**:
  - Because `BlueprintCanvasScene.set_document()` sets `_base_pixmap_item.setVisible(document.base_image_visible)` and only adds objects from `document.visible_objects()`, `render_flattened_image()` (`Ctrl+C` / `Ctrl+S`) automatically respects every layer's eye toggle with zero extra export code.

---

## 5. Planned Files to Create / Update

```text
finecut/
├── docs/
│   └── tickets/
│       └── FC-015-right-side-layer-lane.md             (this ticket)
├── src/
│   └── finecut/
│       ├── domain/
│       │   └── models.py                               (base_image_visible + layer toggle/remove/activate methods)
│       ├── application/
│       │   └── document_controller.py                  (controller methods + undo/redo snapshots)
│       └── ui/
│           ├── toolbar_icons.py                        (create_eye_open_icon, create_eye_closed_icon)
│           ├── layer_lane.py                           (new: LayerLaneWidget & LayerCardWidget)
│           ├── canvas_scene.py                         (respect base_image_visible in set_document)
│           └── main_window.py                          (mount LayerLaneWidget on right side + wire signals)
└── tests/
    ├── unit/
    │   ├── test_domain_models.py                       (layer visibility & removal unit tests)
    │   └── test_document_controller.py                 (controller layer ops & undo/redo tests)
    └── ui/
        └── test_layer_lane.py                          (new: Layer Lane UI, eye toggle, basket delete tests)
```

---

## 6. Open Questions to Resolve Before Implementation

1. **Stacking Order in the Layer Lane:**
   - **Photoshop order (Recommended):** Highest layer (`Layer N`) at the **top** of the lane, stacking down to `Layer 0 - bck` at the **bottom**? Or `Layer 0 - bck` at the top with `Layer N` growing downward?
2. **Basket (Delete) Button on `Layer 0 - bck`:**
   - Since `Layer 0 - bck` defines the canvas dimensions, should its basket button be **disabled** (while its eye toggle still lets you hide the original image — *Recommended*), or should deleting `Layer 0 - bck` replace it with a blank white background?
3. **Layer Card Content (Thumbnail vs. Label Only):**
   - Should each layer card show a compact **thumbnail preview + label** (matching the rectangle in your sketch — *Recommended*), or **label only** (`Layer 0 - bck`, `Layer 1`, `Layer 2`)?
4. **Always Visible vs. Collapsible:**
   - Should the Layer Lane be **always visible** on the right once an image is captured (*Recommended for KIS*), or also have a show/hide toggle button on the toolbar?

---

## 7. Acceptance Criteria

- [ ] After capturing a screen crop, the **Layer Lane** appears on the right side showing `Layer 0 - bck` and `Layer 1`.
- [ ] Creating copied layers (`Layer via copy`) adds `Layer 2 .. Layer N` to the Layer Lane in real time.
- [ ] Clicking the **Eye** icon on any layer (including `Layer 0 - bck`) toggles its visibility on the canvas and in flattened exports (`Ctrl+C` / `Ctrl+S`), and is undoable via `Ctrl+Z`.
- [ ] Clicking the **Basket** icon on a removable layer deletes that layer and its objects from the canvas, and is undoable via `Ctrl+Z`.
- [ ] `ruff check src tests`, `ruff format --check src tests`, `mypy src tests`, and `pytest` all pass with zero errors.
