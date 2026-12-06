# [FC-016] Dedicated Move Tool & Strict Tool Isolation

| Field | Value |
| :--- | :--- |
| **Ticket ID** | `FC-016` |
| **Type** | Feature / Interaction Refactor |
| **Epic / Phase** | Phase 5 — Photoshop-like Layer System |
| **Methodology** | Agile SCRUM (Sprint 5) |
| **Status** | `DONE` (Committed on `develop`) |
| **Target Branch** | `develop` |
| **Priority** | High (Eliminates accidental object drags and enforces clean Photoshop-style tool roles) |

---

## 1. Objective

Introduce a dedicated **Move** tool (`CanvasTool.MOVE`) on the left toolbar strip so that **canvas objects (copied image layers, text annotations, and freehand strokes) can only be moved when the Move tool is active**.

When a layer is created via **`Area Selection -> right-click -> Layer via copy`**:
- The new layer (`Layer N+1`) is created immediately and added to the Layer Lane.
- The selection marquee (`- - - - -`) is cleared immediately and **no dashed selection outline** is left on the canvas.
- The user switches to the **Move** tool whenever they want to select and drag that layer (or any other object).

---

## 2. User Flow

1. **Area Selection (`CanvasTool.AREA_SELECT`)**:
   - Dragging on the canvas always creates/replaces a rectangular selection marquee (never drags existing objects underneath).
   - Right-clicking inside the marquee -> **`Layer via copy`** creates `Layer N+1` immediately, removes the dashed selection marquee (`- - - - -`), leaves the canvas visually clean (no selection box), and updates the right-side Layer Lane.
2. **Move Tool (`CanvasTool.MOVE`)**:
   - Located in the left tool strip alongside `Area Selection`, `Draw`, and `Text` (with a crisp 4-way move-arrows icon).
   - Only when **Move** is selected can the user click and drag any canvas object (`ImageObject` layer, `TextObject`, or `StrokeObject`) to reposition it (strictly one object at a time, with Undo/Redo support).
   - Switching away from **Move** clears active object selection so no dashed selection border lingers while drawing, typing, or selecting areas.
3. **Draw (`CanvasTool.DRAW`) & Text (`CanvasTool.TEXT`)**:
   - **Draw** only draws freehand strokes (never accidentally drags text, images, or strokes).
   - **Text** only creates/commits text annotations via double-click (never drags existing objects).

---

## 3. Scope

### In Scope
1. **Domain Tool Enum (`src/finecut/domain/models.py`)**:
   - Add `MOVE = "move"` to `CanvasTool`.
2. **Move Tool Icon (`src/finecut/ui/toolbar_icons.py`)**:
   - Add `create_move_icon()` rendering a crisp 4-way directional arrows icon (`N/S/E/W`), visually distinct from `New Snip`, `Area Selection`, `Draw`, and `Text`.
3. **Toolbar & Main Window (`src/finecut/ui/main_window.py`)**:
   - Add `self.move_tool_button = QPushButton(self)` to the exclusive `_tool_button_group` on the left tool strip (accessible name `"Move"`, tooltip `"Move tool (drag layers, text, and drawings)"`).
   - Wire `CanvasTool.MOVE` in `set_active_tool()`.
   - Update `_on_layer_via_copy_requested`: after adding the new `ImageGraphicsItem`, do **not** call `select_object(image_obj.id)` — keep the canvas free of any dashed selection border.
   - Update `_on_layer_selected` (clicking a card in the Layer Lane): activates the layer in the Layer Lane without showing a selection outline on the canvas unless the **Move** tool is active.
4. **Strict Tool Isolation in Scene & Items (`src/finecut/ui/canvas_scene.py`, `src/finecut/ui/items/image_item.py`, `src/finecut/ui/items/text_item.py`, `src/finecut/ui/items/stroke_item.py`)**:
   - Sync `ItemIsMovable` / `ItemIsSelectable` and cursor across all scene items whenever `set_active_tool()` is called or an item is added:
     - When `active_tool == CanvasTool.MOVE`: `ImageGraphicsItem`, `TextGraphicsItem`, and `StrokeGraphicsItem` are selectable & movable on single left-drag (showing the clean selection outline only while selected in Move mode).
     - When `active_tool != CanvasTool.MOVE`: all items have `ItemIsMovable = False` and `ItemIsSelectable = False`, `clearSelection()` is called on tool switch, and mouse clicks pass cleanly to the active tool (`Area Selection`, `Draw`, or `Text`).
5. **Update & Add Tests**:
   - Update existing UI tests that previously dragged strokes/texts/copied layers directly in Draw/Text/Area Selection modes so they activate `window.move_tool_button` before dragging (`test_area_selection_layer_copy.py`, `test_freehand_drawing.py`, `test_text_annotation.py`, `test_undo_redo_and_delete.py`, `test_layer_lane.py`, `test_main_window.py`).
   - Add explicit tests verifying:
     - `Layer via copy` removes the selection marquee and leaves **no** selected item / dashed border.
     - Dragging over an image layer, text, or stroke in `Area Selection`, `Draw`, or `Text` mode does **not** move the object.
     - Switching to `Move` allows dragging any image layer, text, or stroke cleanly with full Undo/Redo sync.

### Out of Scope
- Keyboard nudge (arrow keys) for fine-positioning in Move mode (easy future enhancement).
- Multi-object selection / group move.

---

## 4. Technical Design & Architecture Notes (KIS + SOLID)

- **Centralized Interactivity Sync**:
  - Instead of scattering tool checks across every `QGraphicsItem` subclass, `BlueprintCanvasScene._sync_item_movability()` toggles `ItemIsMovable`, `ItemIsSelectable`, and cursor (`SizeAllCursor` vs unset) on all scene items whenever `active_tool` changes or a new item is added.
  - This removes the older double-click move-mode state machine complexity on `StrokeGraphicsItem` (or keeps `enable_move_mode` only if needed) and makes all three object types (`ImageGraphicsItem`, `TextGraphicsItem`, `StrokeGraphicsItem`) behave uniformly.
- **Zero Domain Breaking Changes**:
  - Only adds `CanvasTool.MOVE` to `CanvasTool`; `CanvasDocument` and `DocumentController` stay untouched.

---

## 5. Planned Files to Create / Update

```text
finecut/
├── docs/
│   └── tickets/
│       └── FC-016-dedicated-move-tool-and-tool-isolation.md   (this ticket)
├── src/
│   └── finecut/
│       ├── domain/
│       │   └── models.py                                      (add CanvasTool.MOVE)
│       └── ui/
│           ├── toolbar_icons.py                               (add create_move_icon)
│           ├── items/
│           │   ├── image_item.py                              (respect movability synced by scene)
│           │   ├── text_item.py                               (respect movability synced by scene)
│           │   └── stroke_item.py                             (single-drag move in Move mode + clean selection outline)
│           ├── canvas_scene.py                                (strict tool isolation + _sync_item_movability)
│           └── main_window.py                                 (add move_tool_button; remove post-copy auto-selection)
└── tests/
    └── ui/
        ├── test_main_window.py                                (verify Move button in toolbar)
        ├── test_area_selection_layer_copy.py                  (verify clean post-copy state + Move tool drag)
        ├── test_layer_lane.py                                 (use Move tool when repositioning copied layer)
        ├── test_freehand_drawing.py                           (use Move tool to move strokes)
        ├── test_text_annotation.py                            (use Move tool to move text objects)
        └── test_undo_redo_and_delete.py                       (use Move tool to select objects for Del)
```

---

## 6. Resolved Design Decisions

1. **Uniform Single-Drag Move:** When **Move** is selected, all objects (copied image layers, text, and strokes) move immediately on **single click-and-drag**.
2. **Toolbar Position:** **Move** is placed first on the left tool strip (`New Snip | Move | Area Selection | Draw | Text`).
3. **Default Tool:** **Draw** remains the initial default tool on startup.
4. **Deleting Objects:** `Del` / toolbar Trash deletes the selected object in **Move** mode, while the Layer Lane's Basket deletes whole layers regardless of active tool.

---

## 7. Acceptance Criteria

- [ ] A **Move** tool button with a distinct 4-way arrows icon appears in the left tool strip.
- [ ] Objects (`ImageObject`, `TextObject`, `StrokeObject`) **cannot** be dragged or moved while `Area Selection`, `Draw`, or `Text` is active.
- [ ] Triggering `Layer via copy` immediately creates `Layer N+1`, clears the selection marquee (`- - - - -`), and leaves no dashed selection outline on the canvas.
- [ ] Switching to **Move** allows clicking and dragging any copied image layer, text object, or stroke cleanly, with full Undo/Redo support.
- [ ] `ruff check src tests`, `ruff format --check src tests`, `mypy src tests`, and `pytest` all pass with zero errors.
