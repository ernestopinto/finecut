# [FC-017] Content-Aware "Remove Content" from Area Selection

| Field | Value |
| :--- | :--- |
| **Ticket ID** | `FC-017` |
| **Type** | Feature / Image Editing |
| **Epic / Phase** | Phase 5 — Photoshop-like Layer & Editing Workflows |
| **Methodology** | Agile SCRUM (Sprint 6) |
| **Status** | `DONE` (Released in `v0.1.0` on `develop`) |
| **Target Branch** | `develop` |
| **Priority** | High (Fast cleanup of UI elements, labels, icons, or sensitive data on captured screenshots) |

---

## 1. Objective

Give the user a simple, straightforward way to erase unwanted parts of a screenshot — similar to Photoshop's **Content-Aware Fill**:

1. Select a rectangular region with the existing **Area Selection** tool (`CanvasTool.AREA_SELECT`).
2. Right-click inside the selection marquee.
3. Click **`Remove Content`**.
4. Finecut fills the selected region seamlessly using surrounding pixels, clears the selection marquee, and records the action in Undo/Redo history (`Ctrl+Z` / `Ctrl+Y`).

---

## 2. User Flow

1. User activates the **Area Selection** tool (`CanvasTool.AREA_SELECT`) and drags a rectangle over the unwanted area (e.g., a UI button, badge, desktop icon, or text snippet).
2. User **right-clicks** inside the active selection marquee.
3. The context menu displays:
   - **`Layer via copy`** *(existing)*
   - **`Remove Content`** *(new)*
4. User clicks **`Remove Content`**:
   - Finecut runs the content-removal algorithm on the selected region (sampling surrounding context pixels, respecting HiDPI `device_pixel_ratio`).
   - The selection marquee is cleared and the canvas immediately displays the filled result.
   - The operation is pushed to the Undo stack (`Ctrl+Z` restores the original pixels; `Ctrl+Y` reapplies the removal).
   - Status bar confirms: e.g. `Removed content (140 x 80 px)`.

---

## 3. Architectural Approach (KIS + SOLID)

### 3.1 Domain Port (`ContentRemover`) — Dependency Inversion
Keep the domain, application controller, and UI completely decoupled from any specific image-processing library:

- Add a `ContentRemover(Protocol)` in `src/finecut/domain/ports.py`:
  ```python
  class ContentRemover(Protocol):
      """Port interface for content-aware removal of a rectangular image region."""

      def remove_content(self, source: BaseImage, region: Rect) -> BaseImage:
          """Fill `region` (logical coords) using surrounding context and return the updated image/patch."""
  ```
- Inject `ContentRemover` into `FinecutMainWindow` (with a sensible default adapter, matching `ScreenCapturer`, `ClipboardPort`, and `ImageExporter`).
- Benefit: Unit/UI tests stay fast and deterministic with a `FakeContentRemover`, and the underlying algorithm can be swapped or upgraded later (e.g., from OpenCV Telea to a local AI model) without changing the UI or controller.

### 3.2 Algorithm Options (For Discussion)

| Option | How It Works | Quality | Speed | Packaging Impact |
| :--- | :--- | :--- | :--- | :--- |
| **A. OpenCV Telea Inpainting** *(Recommended)* | `opencv-python-headless` (`cv2.inpaint` with `INPAINT_TELEA`) run on a **padded ROI** (selection + ~24–32 px context border) rather than the full screenshot. | Smooth and clean on UI panels, gradients, lines, and moderate photo textures/wallpapers. | Very fast (~5–30 ms in native C++). | Adds `opencv-python-headless` + `numpy` (~45–60 MB unpacked, ~20–25 MB in Inno Setup). 100% offline. |
| **B. Zero-Dependency Qt/Python Fill** | Pure Python + `QImage`: directional/bilinear border interpolation from the surrounding ring of pixels. | Good on flat solid/gradient UI backgrounds; noticeably blurry/streaky on textured or photographic backgrounds. | Fast for small areas; slower for large HiDPI boxes in pure Python. | **0 MB** added, zero new dependencies. |
| **C. Local AI Inpainting (LaMa ONNX)** | `onnxruntime` + LaMa neural inpainting model. | True Photoshop-grade on complex photos. | Slower on CPU (1–5 s). | Heavy (~200+ MB model + runtime). Overkill for v1; easy to plug in later via `ContentRemover`. |

> **Recommendation:** Start with **Option A (`opencv-python-headless` Telea on a padded ROI)** — it is ~25 lines of simple, readable adapter code, runs almost instantaneously, and handles both flat UI screenshots and textured desktop backgrounds well. If keeping the installer ultra-tiny (zero new dependencies) is a higher priority than photo/texture quality, **Option B** is the zero-dependency fallback.

### 3.3 Document Mutation Model (For Discussion)

| Option | How Result Is Stored | Pros | Cons |
| :--- | :--- | :--- | :--- |
| **1. Non-Destructive Patch Layer** *(reuses `ImageObject`)* | Inpainter returns a cropped filled patch (`BaseImage`) added as a new top layer (e.g. `Layer N`) via `DocumentController.add_image_layer(...)`. | Zero new domain models; non-destructive (`Layer 0 - bck` stays untouched); user can toggle eye icon to compare before/after or delete one patch anytime; tiny Undo snapshots. | Adds a layer entry per removal in the Layer Lane; patch can be accidentally moved when using the Move tool. |
| **2. In-Place Base Image Update** *(replaces `CanvasDocument.base_image`)* | Inpainter composites the filled ROI into a new immutable `BaseImage` and stores it via `DocumentController.replace_base_image(...)`. | Keeps Layer Lane clean; cannot be accidentally dragged with Move tool; subsequent `Layer via copy` & overlapping `Remove Content` calls automatically see the cleaned background; still 100% Undo/Redo-safe. | Only reversible via `Ctrl+Z` (cannot toggle an individual removal off later); each Undo snapshot stores a full `BaseImage`. |

> **Recommendation:** For a blueprinting workflow where users often erase 3–6 UI elements before annotating, **Option 2 (In-Place Base Image Update)** feels most natural and keeps the Layer Lane uncluttered (no accidental dragging of invisible patches), while **Option 1 (Non-Destructive Patch Layer)** gives Photoshop-style non-destructive layer control with zero new domain methods. Let's pick one before implementation.

---

## 4. Planned Scope

### In Scope
1. **Domain Port (`src/finecut/domain/ports.py`)**:
   - Add `ContentRemover` protocol.
2. **Domain & Application (`src/finecut/domain/models.py`, `src/finecut/application/document_controller.py`)**:
   - Depending on Decision 3.3:
     - *If Option 1:* Reuse `DocumentController.add_image_layer(...)` (optionally with a descriptive layer name like `Layer N - Patch`).
     - *If Option 2:* Add `CanvasDocument.with_base_image(new_base_image: BaseImage) -> CanvasDocument` and `DocumentController.replace_base_image(new_base_image: BaseImage) -> CanvasDocument` with Undo snapshot recording.
3. **Infrastructure Adapter (`src/finecut/infrastructure/content_remover.py`)**:
   - Implement the chosen `ContentRemover` adapter with:
     - HiDPI (`device_pixel_ratio`) coordinate conversion matching `crop_base_image`.
     - Padded ROI extraction clamped safely to image bounds (handles selections touching any edge/corner).
     - Clean PNG/QImage/array round-tripping preserving original `width`, `height`, and `device_pixel_ratio`.
4. **Canvas Scene & Context Menu (`src/finecut/ui/canvas_scene.py`, `src/finecut/ui/main_window.py`)**:
   - Add `remove_content_requested = Signal(object)` (`Rect`) on `BlueprintCanvasScene`.
   - Add `trigger_remove_content() -> bool` (validates selection, clears marquee, emits `remove_content_requested`).
   - Add **`Remove Content`** action to `build_selection_context_menu()` below `Layer via copy`.
   - Wire `_on_remove_content_requested(selection_rect: Rect)` in `FinecutMainWindow`:
     - Show wait cursor while running `self._content_remover.remove_content(...)`.
     - Apply update through `DocumentController`, refresh scene + Layer Lane + history buttons, and show status bar confirmation.
5. **Packaging (`pyproject.toml`, `packaging/finecut.spec`)**:
   - If Option A is chosen: add `opencv-python-headless` to `dependencies` in `pyproject.toml` and verify PyInstaller bundling works cleanly.
6. **Automated Unit & UI Tests**:
   - Unit tests for the `ContentRemover` adapter:
     - Removes a contrasting foreground rectangle on a uniform background (filled pixels match surrounding background).
     - Handles selections touching image edges/corners without crashing.
     - Preserves image dimensions and HiDPI `device_pixel_ratio`.
   - UI tests in `tests/ui/test_remove_content.py`:
     - Context menu inside active selection shows both `Layer via copy` and `Remove Content`.
     - Triggering `Remove Content` invokes `ContentRemover`, clears marquee, updates canvas, and supports Undo (`Ctrl+Z`) / Redo (`Ctrl+Y`).

### Out of Scope (Deferred)
- Freeform / lasso / brush-mask selection for removal (this ticket uses the existing rectangular Area Selection).
- User-configurable algorithm knobs (radius, Telea vs. Navier-Stokes toggle, preview dialog) — keep it one-click and straightforward.
- Local AI/deep-learning inpainting models (can be added later as a new `ContentRemover` adapter).

---

## 5. Planned Files to Create / Update

```text
finecut/
├── docs/
│   └── tickets/
│       └── FC-017-content-aware-remove-content.md       (this ticket)
├── pyproject.toml                                       (only if adding opencv-python-headless)
├── src/
│   └── finecut/
│       ├── domain/
│       │   ├── models.py                                (if Option 2: CanvasDocument.with_base_image)
│       │   └── ports.py                                 (add ContentRemover protocol)
│       ├── application/
│       │   └── document_controller.py                   (if Option 2: replace_base_image)
│       ├── infrastructure/
│       │   └── content_remover.py                       (new: ContentRemover adapter)
│       └── ui/
│           ├── canvas_scene.py                          (context menu action + remove_content_requested signal)
│           └── main_window.py                           (inject ContentRemover + handle signal)
└── tests/
    ├── unit/
    │   └── test_content_remover.py                      (new: adapter unit tests)
    └── ui/
        └── test_remove_content.py                       (new: end-to-end context menu, removal & undo/redo tests)
```

---

## 6. Resolved Design Decisions

1. **Algorithm choice:** **Option A (upgraded) — `opencv-contrib-python-headless` (`cv2.xphoto.INPAINT_SHIFTMAP` in CIE Lab on a padded ROI, with `INPAINT_NS` fallback)** — patch-based Shift-Map avoids Telea's 45° medial-axis pyramid artifacts on large rectangles and horizons, runs 100% offline in native C++.
2. **Document storage model:** **Option 2 — In-place image update** (`CanvasDocument.with_base_image` + `CanvasDocument.replace_image_object`) — works on any visible image layer (`Layer 2+` copied image layers as well as `Layer 0 - bck`), leaves drawing/text layers untouched, keeps Layer Lane clean, and stays 100% Undo/Redo-safe.

---

## 7. Acceptance Criteria

- [x] Right-clicking inside an active Area Selection marquee opens a context menu containing both **`Layer via copy`** and **`Remove Content`**.
- [x] Clicking **`Remove Content`** fills the selected region seamlessly using surrounding pixels, clears the selection marquee, and updates the canvas immediately.
- [x] Works accurately on standard (100%) and HiDPI (125% / 150% / 200%) screenshots and when selections touch the canvas border.
- [x] `Ctrl+Z` (Undo) cleanly restores the pre-removal image and `Ctrl+Y` (Redo) reapplies it.
- [x] Flattening/export (`Ctrl+C` / `Ctrl+S`) reflects the removed content accurately.
- [x] `ruff check src tests`, `mypy src tests`, and `pytest` all pass with zero errors.
