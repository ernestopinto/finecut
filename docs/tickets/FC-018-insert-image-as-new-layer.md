# [FC-018] Insert Image from File as a New Layer

| Field | Value |
| :--- | :--- |
| **Ticket ID** | `FC-018` |
| **Type** | Feature / Layer System |
| **Epic / Phase** | Phase 5 — Photoshop-like Layer & Editing Workflows |
| **Methodology** | Agile SCRUM (Sprint 6) |
| **Status** | `DONE` (Released in `v0.1.0` on `develop`) |
| **Target Branch** | `develop` |
| **Priority** | High (Final feature before release: compose external images/assets onto screenshots) |

---

## 1. Objective

Allow the user to import an external flat raster image from disk directly into the current Finecut canvas as a **new independent layer** named after the image file, which then behaves identically to any other image layer (movable, hideable, deletable, editable with `Remove Content`, undoable/redoable, and included in flattened export).

---

## 2. User Flow

1. User clicks the **`Insert Image`** action icon button in the top-left toolbar (next to `New Snip`, optional shortcut `Ctrl+I`).
2. Windows File Explorer opens filtered to supported flat image formats:
   - **Allowed:** `.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp`
   - **Excluded (for now):** `.psd`, `.tif`/`.tiff`, `.gif`, and any non-image/corrupted files.
3. User selects an image file (e.g., `company-logo.png`) and clicks **Open**:
   - Finecut validates the file extension and decodes the image (preserving alpha transparency for `.png`/`.webp`).
   - If the image is larger than the canvas, it is scaled down cleanly (preserving aspect ratio) to fit inside the canvas (see Open Decision #2).
   - Finecut creates a new top layer named after the file stem (e.g., **`company-logo`**) containing an `ImageObject` positioned on the canvas.
   - The new layer immediately appears at the top of the **Layer Lane** with its thumbnail, eye visibility toggle, and delete basket.
   - From that point on, the user can drag it with the Move tool, toggle its visibility, delete it, run `Remove Content` on it, undo/redo (`Ctrl+Z`/`Ctrl+Y`), and export/copy (`Ctrl+C`/`Ctrl+S`).
   - Status bar confirms: e.g. `Inserted layer 'company-logo' (320 x 180 px)`.
4. If the user cancels the dialog, nothing changes. If an unsupported or invalid file is chosen, a clear message is shown in the status bar without crashing.

---

## 3. Architectural Approach (KIS + SOLID)

### 3.1 Reuse Existing Layer Pipeline (Zero New Domain Models)
`CanvasDocument.add_layer_with_object(...)`, `DocumentController.add_image_layer(..., layer_name=...)`, `ImageObject`, `ImageGraphicsItem`, `LayerLaneWidget`, and `Remove Content` **already support named image layers** out of the box!

We only need:
1. **`ImageLoader` Port (`src/finecut/domain/ports.py`)**:
   - Protocol with `load_image(self, file_path: Path) -> BaseImage` (matches `ScreenCapturer`, `ClipboardPort`, `ImageExporter`, `ContentRemover`).
2. **`QtFileImageLoader` Adapter (`src/finecut/infrastructure/image_loader.py`)**:
   - Defines `SUPPORTED_IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp"})` and `FILE_DIALOG_FILTER = "Images (*.png *.jpg *.jpeg *.webp *.bmp)"`.
   - Validates extension first (explicitly rejecting `.psd`, `.tif`, `.tiff`, `.gif`, etc. even if the user bypasses the Explorer filter).
   - Loads via `QImage` / `QPixmap` (respecting EXIF orientation via `QImageReader.setAutoTransform(True)` so phone/camera JPEGs don't come in sideways!), preserves alpha transparency, and encodes into `BaseImage`.
3. **Toolbar Icon & Main Window Wiring (`src/finecut/ui/toolbar_icons.py`, `src/finecut/ui/main_window.py`)**:
   - Add `create_insert_image_icon()` (crisp 24px vector picture-frame + `+` badge matching existing toolbar icons).
   - Add `insert_image_button` right next to `new_snip_button` in the top-left toolbar (plus optional `Ctrl+I` shortcut).
   - Inject `image_loader: ImageLoader | None = None` into `FinecutMainWindow`.
   - Add `insert_image_from_file(file_path: Path | None = None) -> bool` (accepting an optional path makes UI testing clean without mocking native dialogs, matching `save_blueprint_to_file`).
4. **Long Filename Polish (`src/finecut/ui/layer_lane.py`)**:
   - Ensure long imported filenames don't stretch or break the fixed 212 px Layer Lane card width (e.g., elide or cap width cleanly with full name in tooltip).

---

## 4. Planned Scope

### In Scope
- Top-left toolbar action button (`Insert Image`) with custom vector icon.
- Windows Explorer file picker restricted to `.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp`.
- Strict extension & decode validation (excluding `.psd`, `.tif`/`.tiff`, `.gif`).
- EXIF auto-orientation (`QImageReader.setAutoTransform(True)`) and full PNG/WebP alpha transparency preservation.
- New top layer named after the file stem (`Path(file_path).stem`) via existing `DocumentController.add_image_layer(...)`.
- Full compatibility with Move tool, Layer Lane (thumbnail, eye toggle, delete, active highlight), `Remove Content`, Undo/Redo, and Flatten/Export.
- Automated unit tests (`tests/unit/test_image_loader.py`) and UI tests (`tests/ui/test_insert_image_layer.py`).

### Out of Scope (Deferred)
- Layered/animated formats (`.psd`, `.tif`/`.tiff`, `.gif`).
- Interactive resize / scale / rotate handles on `ImageGraphicsItem`.
- Drag-and-drop image files directly onto the window (easy follow-up later using the same `insert_image_from_file` method).

---

## 5. Planned Files to Create / Update

```text
finecut/
├── docs/
│   └── tickets/
│       └── FC-018-insert-image-as-new-layer.md          (this ticket)
├── src/
│   └── finecut/
│       ├── domain/
│       │   ├── __init__.py                              (export ImageLoader)
│       │   └── ports.py                                 (add ImageLoader protocol)
│       ├── infrastructure/
│       │   ├── __init__.py                              (export QtFileImageLoader)
│       │   └── image_loader.py                          (new: QtFileImageLoader + format validation)
│       └── ui/
│           ├── toolbar_icons.py                         (add create_insert_image_icon)
│           ├── layer_lane.py                            (safe elision/tooltip for long layer names)
│           └── main_window.py                           (toolbar button, shortcut, insert_image_from_file)
└── tests/
    ├── unit/
    │   └── test_image_loader.py                         (new: valid formats, alpha, rejected .psd/.tiff/.gif)
    └── ui/
        └── test_insert_image_layer.py                   (new: end-to-end insert, move, hide, delete, undo/redo)
```

---

## 6. Resolved Design Decisions

1. **No document loaded yet:** **Option A** — open the picked image as the new document's `Base Image`; when a document is already loaded, insert it as a new top layer named after the file stem.
2. **Oversized imported images:** **Option A** — if the image exceeds the canvas bounds, scale it down (preserving aspect ratio) to fit within 80% of the canvas size and center it; otherwise keep 1:1 size and center it.
3. **Active tool after inserting:** **Option A** — auto-switch to the **Move** tool and select the newly inserted layer so the user can drag it into position immediately.

---

## 7. Acceptance Criteria

- [x] Top-left toolbar displays the `Insert Image` icon button next to `New Snip`.
- [x] Clicking `Insert Image` opens File Explorer filtered to `.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp`.
- [x] Attempting to load `.psd`, `.tif`, `.tiff`, `.gif`, or invalid files is cleanly rejected with a status bar message.
- [x] A valid image is imported onto a new top layer named after the image filename (stem), preserving transparency and EXIF orientation.
- [x] The imported layer appears in the Layer Lane with thumbnail, eye visibility toggle, and delete basket, and works seamlessly with Move, `Remove Content`, Undo/Redo (`Ctrl+Z`/`Ctrl+Y`), and Export (`Ctrl+C`/`Ctrl+S`).
- [x] `ruff check src tests`, `mypy src tests`, and `pytest` all pass with zero errors.
