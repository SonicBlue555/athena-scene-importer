# Athena Scene Importer for Blender

Import backgrounds and cameras from **Athena: Awakening from the Ordinary Life**
(SNK, PSX, Japan, 3 discs) into Blender directly from the disc images.

- **Scenes** — the searchable **Import Athena Scene** dialog lists all 1283
  backgrounds from the three discs, filtered by a **Disc** dropdown (All discs /
  Disc 1 / Disc 2 / Disc 3) and a **Category** dropdown:
  - **Game backgrounds** (1065, default) — 512×160 field scenes: TIM backgrounds (821)
    and raw `0x7777` blocks (244); **766 of them carry the game's real 3D camera**
    (701 TIM + 65 raw), the other 299 are 2D-only (`· 2D`);
  - **Menu / full-screen TIMs** (218) — the other full-screen 4:3 TIMs: title, logos,
    options, disk change, panels (no camera data);
  - **All scenes** (1283).
  Per disc: D1 86 field + 45 menu, D2 572 + 100, D3 407 + 73.

  Identifiers are `d{disc}_tim{NNN}` / `d{disc}_raw{NNN}` (NNN = file-order index
  in `PSATHENA.BIN`); the label shows the game's **scene number** (when the scene
  is in `PSATHENA`'s scene table, see below), native size → display size and
  `camera H=…` or `· 2D`: `scene 2 · d1_tim088 — 512x160 → 512x274 · camera H=482`,
  `scene 32 · d1_raw001 — 512x160 → 512x274 · camera H=964`,
  `d1_tim079 — 512x240 → 512x384`,
  `scene 43 (part 2) · d2_raw060 — 512x160 → 512x274 · 2D`.
  Search matches the scene number (`scene 9`), id (`d1_raw001`, `tim088`), size
  (`512x274`, `512x384`), offset (`953800`), `camera` (766 scenes) or `· 2D`
  (299 scenes) within the selected disc and category.
- **Scene numbers** — `PSATHENA.BIN`'s first gap holds the field scene tables
  (EXE scene loader `0x80015d90`): cumulative `(u32 sector offset, u32 sector count)`
  pairs indexed by scene number, each table's scene 0 starting at its first scene's
  metadata-prefix sector. Each range holds the prefix + 512×160 TIM + its overlay
  TIMs (the `0x1111` sprites), or a raw `0x7777` block.
  - D1: 1 table (0x13dd4, base sector 2962, 279 scenes) → 80/86 field scenes numbered.
  - D2: 3 tables (0x1c950 / 0x8d25c / 0x10b34c, bases 2963 / 23823 / 40833;
    767 + 576 + 194 scenes) → 532/572 numbered; later tables shown as `(part 2)`,
    `(part 3)`.
  - D3: 2 tables (0xa86dc / 0x134ed4, bases 2965 / 26151; 761 + 431 scenes) →
    367/407 numbered; second table shown as `(part 2)`.
  979 of 1065 field scenes get a scene number; the 86 field TIMs without a metadata
  prefix have none. **The game data has no scene-name strings** — the archive only
  holds TIMs, camera/sprite metadata and Japanese dialogue scripts — so the scene
  number is the only game-provided identifier.
- **Areas** (`File > Import > Athena Area`, `athenalib.group_areas`) — there is no
  area-id field in the data, but the scene tables list scenes by area and the camera
  world positions confirm it: views of the same room sit within a few metres of
  each other, corridor views continue along the previous camera's view axis. The
  importer groups consecutive scene numbers into areas with that rule (within
  17000 units / 8.3 m, or up to 40000 units / 19.5 m within 25° of the previous
  camera's forward axis; 2D-only scenes join the current area without bridging):
  **284 areas** — D1 17, D2 88 + 22 + 3, D3 114 + 40 — covering all 979 numbered
  field scenes. Examples: `d1_a01` scenes 0–5 (plaza, 6 views), `d1_a02` scenes 6–13
  (stairwell + corridor, 8 views: tim099, tim103, tim107, tim110, tim112, tim114,
  tim117, tim120), `d1_a03`/`d1_a04`/`d1_a06` (three classrooms, 5 views each),
  `d1_a05` scenes 24–26 (red corridor + 2D raw000).
  **Import Athena Area** imports every scene of the area as its own camera rig and
  adds **timeline markers** `F_01..F_N` on frames 1..N with `marker.camera` set, so
  scrubbing the timeline switches the active camera and backdrop through the area's
  shots (like the RE2 add-on). Scene descriptions in the scene dialog show the area
  (`· area 2 (scenes 6–13)`), so searching `area 2` lists its scenes. Area dropdown
  labels are plain ASCII.
- **Backgrounds** — decoded straight from `PSATHENA.BIN` on each disc (4bpp/8bpp
  TIM with CLUT, or raw 0x7777 block with 256-colour CLUT) and resampled to the
  in-game display aspect:
  - 512x160 field backgrounds and raw blocks → **512x274 (28:15)** — the game
    runs a 512x224 framebuffer shown on 4:3 (pixel aspect 7/12); the 512x160
    background fills the top 160 lines and the bottom 64 lines are the text window.
  - other full-screen TIMs (134/148/156/200/216/224/240 rows) → **512x384 (4:3)**.
  Each scene gets a **camera rig** like the RE2 RDT add-on: camera
  `{ident}_Camera` (with the same image as its Blender **Background Image**,
  viewport-only) and a **backdrop card** `{ident}_BG` (emission-material plane
  parented to the camera, packed image, nearest-neighbour `Closest` sampling).
  The scene render resolution is set to the background's display size with square
  pixels. The **N-panel → Athena** tab has **Toggle Background Mode** to switch
  between the backdrop cards and the camera Background Images.
- **Cameras** — **766 scenes carry the game's real GTE camera**:
  - **701 field TIM backgrounds** — the camera is in the metadata prefix right
    before the TIM: zeros up to a 0x800 boundary, a 32-byte `0x7777` camera record
    and a `0x1111` scene-object list ending exactly where the TIM starts
    (D1 67, D2 293, D3 341 TIMs). The other 120 field TIMs have no metadata
    prefix (2D-only frames).
  - **65 raw `0x7777` blocks** (D1 11, D2 54, D3 0) — the camera is at the start of
    the block. The other 179 raw blocks are 2D-only.
  The record is `u16 magic 0x7777, u16 H, s32 eye[3], s32 target[3], s32 roll`
  (zeroed on 2D-only frames).
  - `eye` / `target` are placed in Blender (`(x, y, z)` game Y-down →
    `(x, z, -y)` Blender Z-up), world scale **2048 units = 1 m** (1 unit = 0.5 mm).
    Calibrated on the corridor scenes: eye heights above the y=0 floor are
    1638/2048/2662 units = 0.8/1.0/1.3 m, and at that scale the 512x160
    backgrounds give ~2.2 m doors, 1.6 m Aya and a ~1.75 m background man;
    eye→target is 16384 units = 8 m. The backdrop card sits 16 m from the camera.
  - Orientation: `R = Rz(roll) * Rx(pitch) * Ry(yaw)` looking from eye to target
    with world up = -Y (decoded from EXE `0x80074858`); the roll angle is
    `roll_4096` from EXE `0x80074df8` (360° = 4096).
  - Lens: `sensor_fit = VERTICAL`, **square pixels, focal length H display pixels**
    over the 512x274 frame: vertical FOV = `2*atan(137/H)`, horizontal FOV =
    `2*atan(256/H)`, lens shift `shift_y = 0.2` so the optical axis sits at
    framebuffer row 112 (display row 191.8 of 274). The pre-rendered backgrounds
    match this square-pixel projection: corridor vanishing point x = 256 − H·tan(yaw)
    and horizon row = 191.8 − H·tan(pitch) (e.g. tim_112 VP x 93 measured vs 91.5
    predicted; tim_103 stair edges/steps fit at rms ~1 px). The GTE's own character
    projection is anamorphic (vertical focal 274/160·H), but the backgrounds are not;
    earlier versions used the anamorphic vertical FOV over the 512x274 frame, which
    made the camera 1.71× too zoomed in and the horizontal FOV too narrow.
    Alignment test checks axis, vertical and off-axis points (max error 0.01 px).
  - 2D-only scenes (the 299 `· 2D` field scenes and the 218 menu TIMs) get a simple
    framing camera (vertical FOV 40°) with the card filling the frame.
- **Camera rig** — RE2-style camera views:
  - `{ident}_Camera` with `show_name` enabled; for cameras with roll 0 a
    `{ident}_Focus` empty sits at the look-at target and the camera has a
    `TRACK_TO` constraint (`TRACK_NEGATIVE_Z`, `UP_Y`) pointing at it. The 35 of
    766 rolled cameras (e.g. `d1_raw003`, −31°) keep their exact matrix without a
    constraint so the roll is preserved.
  - `{ident}_BG` backdrop plane parented to the camera, in the `Backgrounds`
    collection. In an area import the planes are keyed `hide_viewport` /
    `hide_render` (CONSTANT) so only the current shot's plane is visible per
    frame, and the camera's Background Image follows the same cut.
  - Timeline markers `F_01..F_N` on frames 1..N with `marker.camera` bound, so
    scrubbing switches the active camera (and the area's shots).
  - Re-importing the same scene/area removes its previous objects, markers,
    collections and orphaned images/materials first (no duplicates).
- **Collections / Outliner** — each import creates a root collection
  `ATH {import}` with child collections `Cameras` and `Backgrounds` (like the
  RE2 add-on's `Cameras`/`Backgrounds`). The **Athena** N-panel lists each
  import's collections with viewport/render visibility toggles
  (`RESTRICT_VIEW_*` / `RESTRICT_RENDER_*`) and the background-mode switch.
- **Japanese text** — game strings in `PSATHENA.BIN` (dialogue, menus) are
  Shift-JIS/CP932; `athenalib.decode_sjis()` decodes them to Unicode (tested on
  real game strings, e.g. `理香：…鍵あったんだ。`), never Latin-1. Blender 5 ships
  Noto Sans CJK so Unicode Japanese displays correctly in the UI. There is no
  area/scene name table in the game data (only dialogue scripts), so the importer's
  area and scene labels are ASCII identifiers, not game text.

No game data is included: you need your own copies of the three Japanese Athena
PSX discs to use the importer.

Supported source: the three Japanese PSX discs (`.cue`/`.bin`); the importer reads
the ISO9660 disc images and `PSATHENA.BIN` directly - no extraction step is needed.

## Install

Copy the `athena_scene_importer` folder into your Blender addons directory
(e.g. `%APPDATA%\Blender Foundation\Blender\<version>\scripts\addons\`), then
enable **Import-Export: Athena Scene Importer** in Edit > Preferences > Add-ons.

Or download the zip from the [Releases](../../releases) page (or zip the
`athena_scene_importer` folder yourself) and use Preferences > Add-ons > Install...

## Use

1. **Edit > Preferences > Add-ons > Athena Scene Importer**: set **Disc folder**
   to the folder holding the three disc folders (or a single disc folder / `.cue`).
   The scene list is scanned once and cached in memory for that folder (~0.3 s).
2. `File > Import > Athena Scene (PSX discs)`: pick a **Disc** (All discs or 1/2/3)
   and a **Category** (default **Game backgrounds** — all 512×160 field scenes;
   switch to **Menu / full-screen TIMs** for title/logo/option screens), type in
   **Search** to filter within it (e.g. `scene 9`, `camera`, `· 2D`, `tim088`,
   `512x274`), pick a scene and press OK.
3. The camera rig and background are created, the scene resolution is set to the
   background display size, and the scene camera is made active. The N-panel
   **Athena** tab toggles between the backdrop cards (visible in F12 renders) and
   the camera Background Images (viewport only).
4. `File > Import > Athena Area — cameras on timeline (PSX discs)`: pick a **Disc**
   (and optionally **Search** for a scene id or number, e.g. `tim110` or `scene 9`),
   pick an **Area** and press OK. Every scene of the area is imported as its own
   camera rig (camera + focus + backdrop card) with keyed backdrop visibility, and
   timeline markers `F_01..F_N` with their cameras are set on frames 1..N, so
   scrubbing the timeline flips through the area's views.

Notes:

- For colours that match the game set the scene's **View Transform** to
  **Standard** — Blender's default **AgX** washes the backgrounds out. The add-on
  leaves your color management untouched.
- Backdrop cards are real emission geometry, so they appear in F12 renders; in the
  viewport they need Material Preview or Rendered shading. Camera Background
  Images are lighter but visible only through the camera and never in F12 renders.
- Importing a scene overwrites the scene render resolution with that scene's
  background size.
- If no disc folder is set the import reports an error and asks you to set the
  preference first.

## Tests

All tests need the folder holding the three Athena discs. Pass it as an argument
or set the `ATHENA_DISC_DIR` environment variable — there is no built-in default.
For the Blender tests pass the folder after `--`, e.g.
`blender.exe --background --python test_operator.py -- "<path-to-Athena-folder>"`.

```
python test_athenalib.py [disc-folder]    # scan / decode / camera math (no Blender)
blender.exe --background --python test_operator.py -- [disc-folder]
blender.exe --background --python test_alignment.py -- [disc-folder]   # Blender camera vs the GTE projection
blender.exe --background --python test_render.py -- [disc-folder]      # F12 render vs background
```

`test_render.py` also saves its renders as `render_athena_<id>.png`.

## Known limits

- **No 3D geometry or walkmesh yet**: only backgrounds and cameras are imported.
  The `0x1111` lists in the scene metadata are 2D scene-object/sprite records
  (screen rectangle x/y/w/h, flags, colour, 3D offset words; the first two entries
  are the two 256×160 halves of the background) — they are not a walkmesh and are
  not imported. No polygon walkmesh/collision mesh was found in the scene metadata
  (the prefix contains only the camera and this object list); player walking /
  collision logic appears to live in the field overlay code, which is not decoded.
- **Anamorphic GTE projection vs square-pixel backgrounds**: the pre-rendered
  backgrounds are square-pixel with focal `H` over the 512×274 frame (see Cameras
  above), and the Blender camera matches them. The GTE's own 3D character
  projection is anamorphic (vertical focal 274/160·H on the 4:3 display), so any
  future 3D geometry placed on these cameras will need that ratio handled.
- **Camera projection centre**: OFX/OFY = (256, 112) is assumed from the 512x224
  framebuffer and the libgs `SetGeomOffset` path; it is not confirmed against a
  rendered 3D object in an emulator.
- **2D-only scenes** (299 field scenes + 218 menu TIMs) have no camera record in the
  data; their framing camera is a convenience so the backdrop fills the frame in
  renders.
- **Text window / status bar UI** is not part of the backgrounds and is not
  composited; for 512x160 scenes the bottom 110 rows of the 4:3 frame (text area)
  are simply not included (the image is the 512x274 background region).
- Static state only: no runtime camera motion deltas (`+0x824..0x83c`, zero in
  the file), no sprite animation, no scrolling.
- 512x274 is rounded from 274.29 (exact 28:15); the 0.1% difference shifts the
  far right edge of a 512-wide image by ~0.3 px.
- Japanese discs only (the three-disc release); `PSATHENA.BIN` layout is the same
  on all three discs.

## Format summary

- **Discs**: `PSATHENA.BIN` in the ISO9660 root (LBA 433), 21.6 / 92.4 / 77.8 MB.
- **TIM backgrounds**: standard PSX TIM, 4bpp or 8bpp with embedded CLUT; 512 wide
  and ≥120 rows tall. A 512×160 field TIM is preceded by a metadata prefix: zeros
  up to a 0x800 boundary, a 32-byte `0x7777` camera record and a `0x1111`
  scene-object list (`count` + `count` × `0x34`-byte records) ending exactly at the
  TIM start. Menu TIMs of other heights have no prefix.
- **Raw 0x7777 blocks**: `0x14800` bytes on a 2048-byte boundary:
  `+0x000` 0xD4 header (`0x7777` camera record, `0x1111` constant 2-entry list at
  +0x50), `+0x0D4` 256-entry RGB15 CLUT, `+0x2D4` 512x160 8bpp image, `+0x142D4`
  padding.
- **Camera record** (32 bytes): `u16 magic 0x7777, u16 H, s32 eye[3], s32 target[3],
  s32 roll`; zeroed on 2D-only frames. EXE loader `0x8005fd88` (and `0x8005965c`
  for runtime/script cameras); per-frame view builder `0x800594f4` / `0x80074858`;
  roll conversion `0x80074df8`.

## License

GPL-3.0 — see [LICENSE](LICENSE).

Formats were reverse-engineered from the Athena: Awakening from the Ordinary Life
PSX discs and executable.

Athena: Awakening from the Ordinary Life is a trademark of SNK. This project is
not affiliated with or endorsed by SNK and ships no game data.
