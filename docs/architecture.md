# Architecture

Embedder ships as a pure-Python wheel, `embedder_any.whl`, which OrcaSlicer loads as a plugin. The
sources live in `src/embedder/`, and `scripts/build.py` packs them. The tab's page is a Vue 3 + Tailwind CSS
project in `ui/`, built into one offline HTML file (`src/embedder/ui/app.html`) with a three.js viewer.

## Why it works on a copy

OrcaSlicer 2.5 plugins cannot edit live geometry or draw in Orca’s 3D view.
`project.load` uses `plater().export_3mf_copy(path)` for the source. `project.apply` saves a new
`.3mf` in plugin storage. Only the separate **Open in OrcaSlicer** action sends `project.open`.

## Modules

| Module | Job | Uses `orca`? |
|---|---|---|
| `plugin.py` | Capabilities, permissions, storage folder, settings store, page HTML, command dispatch, opening a file in OrcaSlicer | yes |
| `session.py` | One job: load a copy, serve meshes in chunks, plan pockets, write the applied copy | no |
| `pocket.py` | Pocket rules: layer grid, embedded and open shapes, blocks, warnings, pause heights and pause text | no |
| `threemf.py` | Read a 3MF project; write a copy with new negative parts, removed parts and pauses | no |
| `geometry.py` | 4x4 matrices, 3MF and config transform strings, hexagon and vented box meshes, face tilt | no |
| `presets.py` | Built-in insert table, validation of user presets | no |
| `settings.py` | Validated settings store (JSON file) | no |
| `mesh.py` | Vendored from the shared Orca UI foundation: announces Embedder in an in-memory registry other plugins of the set read (presence only; requests are just logged) | no |
| `ui/app.html` | The Embedder tab: one compiled Vue page, built from `ui/`. The wheel ships it as a plain file, `embedder/app.html`, read with `pkgutil.get_data` | - |

Only `plugin.py` imports `orca`, so everything else is tested without OrcaSlicer. All modules are
standard library only (Python 3.12 or newer).

## Capabilities and threads

One capability: a Pages capability named **Embedder**, shown as a tab next to Prepare, Preview and
Device. The plugin asks for the `threading` permission.

The page bridge runs on OrcaSlicer's UI thread. Two commands need that thread:

- `project.load` calls `export_3mf_copy` (UI thread only), then parses the copy on a worker thread.
- `project.open` asks the OS to open the applied file.

Parsing and writing run on the plugin's own threads (`_worker` in `plugin.py`), which reply later with
the request id. Everything the plugin writes stays in the storage folder.

**Posting from a worker thread.** The worker posts its `progress` messages and the late `reply` straight
through `post_message`. The host does not document `post_message` as thread-safe, so this choice rests on
the family's practice: u1control (released 0.5.0 to 0.6.0) and kobracontrol post every command reply and
status push from their service threads the same way, with no hop to the UI thread, and that has held up in
OrcaSlicer 2.5. Organizer is the one sibling that is stricter (worker posts are dropped and its page polls).
If a host release ever needs it, the fallback is the same polling: keep the result in the session and let
the page ask with a `job.status` command on the UI thread.

Old job folders are deleted on a short-lived thread, so a new load never waits for them; a worker that
was still reading a dropped job answers `stale_job`.

## Storage

```text
<storage>/settings.json                                 settings and user presets
<storage>/jobs/<job id>/source.3mf                      the exported copy of the open project
<storage>/<stem>-embedder-<YYYYmmdd-HHMMSS>-<id6>.3mf   an applied copy (-2, -3 if the name exists)
```

Starting a new load deletes the older job folders.

Cleanup protects the newest copy of each project, identified by the stem before the first
`-embedder-`, and copies written by this process. Loading a copy leaves a `<copy>.reader-<pid>`
lease. Listing copies renews the lease. Loading another project releases it. Leases of ended
processes and those older than `STALE_JOB_DAYS` lapse.

A regular file directly in storage must match the generated name and have a readable owner note
with the original write time and SHA-256 checksum. Content checks and removal run off the UI thread.
Legacy, missing, malformed and changed records go to manual review. After Apply, verified eligible copies past the most recent
`KEEP_COPIES` (10), or older than `KEEP_DAYS` (30), may be pruned. The reply counts these in
`pruned`. A manual clear accepts a single-use confirmation of the listed file versions. It intersects
that snapshot with a fresh eligibility list. Both paths recheck leases, writer, device, inode, change
time, write time, size and contents before unlinking.

## Page protocol

The page and the plugin exchange JSON through `orca.postMessage` and `post_message`.

Page to plugin:

| type | fields | effect |
|---|---|---|
| `cmd` | `id`, `cmd`, `args` | run a command below; the answer is a `reply` with the same `id` |
| `ui_language` | `value` | store the page's language choice (`auto`, `en`, `pt-BR`, `es`, `de`, `zh-CN`, `pl`, `ru`) |

Plugin to page:

| type | fields |
|---|---|
| `reply` | `id`, `result` or `error` (`{code, detail}`) |
| `progress` | `job`, `stage` (`meshes`), `done`, `total` while a project is parsed |

### Commands

| `cmd` | `args` | `result` |
|---|---|---|
| `hello` | | `{version, settings}` |
| `settings.get` | | the effective settings |
| `settings.save` | `settings` | the effective settings after validation |
| `presets.list` | | `{builtin, user}` |
| `presets.save` | `preset` | `{id, user}`; new user presets get an id that starts with `user-` |
| `presets.delete` | `id` | `{user}` |
| `project.load` | | the job description below (asynchronous) |
| `mesh.chunk` | `job`, `object`, `part`, `kind` (`pos` or `idx`), `i` | `{i, chunks, bytes, data}` (base64) |
| `pocket.plan` | see below | the planned pocket or a block |
| `pocket.auto_fridge` | `job`, `object` (index or `"all"`), `count` (`auto` or 1–8), `spread`, optional `magnet_grade` / `fridge_surface`, insert, pocket options, `others`, `remove` | `{items, count, short, skipped}` with a plan and arguments per candidate. Skipped or undersupplied objects carry their name and reason. |
| `project.apply` | `job`, `pockets` including each plan’s `revision`, and `remove` | `{path, name, pockets, removed, placements, pauses, suppressed, warnings, pruned}`. Each effective pause has `top_z`, comment `extra` and structured `items`. |
| `project.open` | `path` | `{open: "asked" or "none"}`; error `open_denied` when OrcaSlicer's prompt to start a program was answered No |
| `copies.status` | | `{count, bytes, kept}`, optional `review` filenames and `confirmation` for an eligible set |
| `copies.clear` | `confirmation` | `{removed, freed, failed}` plus the updated status |

`project.open` only accepts a `.3mf` that sits directly in the storage folder. `pocket.auto_fridge` takes magnet
inserts only (`not_magnet` otherwise). Each applied copy has a `<copy>.owner` note, `<pid> <mtime_ns> <sha256>`. The digest comes from
the completed private ZIP before publication. Any mismatch or read failure protects the copy.

### Settings

| key | default | range |
|---|---|---|
| `ui_language` | `auto` | `auto`, `en`, `pt-BR`, `es`, `de`, `zh-CN`, `pl`, `ru` |
| `xy_clearance` | 0.2 mm | 0 to 1; added on each side of the insert's width or diameter |
| `z_clearance` | 0.2 mm | 0 to 1; added to the insert's thickness |
| `cover_magnet` | 1.0 mm | 0 to 10; material sealed over an embedded magnet |
| `cover_nfc` | 0.6 mm | 0 to 10; the same for an NFC tag |
| `magnet_grade` | `N35` | `N35`, `N42`, `N52`, `ferrite`; used by `pocket.auto_fridge` hold estimates |
| `fridge_surface` | `steel` | `steel`, `stainless`, `board`; used by `pocket.auto_fridge` hold estimates |
| `user_presets` | `[]` | at most 200 valid presets |
| `pocket_shapes` | `{}` | preset id (1 to 40 characters) to the pocket shape picked for it, newest last; the newest 500 are kept, and `presets.delete` drops the preset's entry |

### Loading and meshes

`project.load` exports the copy, records the project path and the current plate, and reads a few live
preset values (`layer_height`, `initial_layer_print_height`, `machine_pause_gcode`, `print_sequence`,
`raft_layers`, `printable_area`) for projects that carry no settings of their own. The reply describes the
job: the job id, project name, plate, `settings`, global `blocks`, the `objects` on the plate (each with its
parts, vertex and triangle counts, chunk counts and an `embedded_block` code), the `existing` Embedder
parts, the saved `pauses` and the `refresh_pauses` flag. A retained pocket that cannot be placed on
the new grid carries a `block`. Apply refuses with `kept_blocked` until it is marked for removal.

Meshes are sent in plate coordinates. The page pulls them in chunks of 256 KiB of raw bytes
(`CHUNK_BYTES`), base64-encoded, positions as float32 and indices as uint32, so one message stays small.
A reply to a stale job id fails with `stale_job`.

An instance is assigned by the object id and instance number in `<plate>/<model_instance>` in
`model_settings.config`. For unlisted instances, known bed bounds also apply to a single plate.
Parked copies outside those bounds contribute no printed inserts.

### Planning

`pocket.plan` takes `job`, `object` (index into the job's objects), `part`, `tri` (the clicked triangle),
`point` (plate frame), `preset` (id) or `custom` (`{kind, shape, d, t}` or `{kind, shape, l, w, t}`; `kind` is `magnet`, `nfc` or `nut`),
`mode` (`open` or `embedded`), and optionally `pocket_shape` (`circle`, `hexagon`, `square` or `rectangle`; left out:
the insert's default, a hexagon for a disc and a rectangle for a block; anything else plans as blocked `bad_shape`),
`cover`, `spin` (degrees about the pocket axis), `polarity` (magnets only: `N` or `S`, added to the pause text as "N up"; OrcaSlicer 2.5.3 shows that text nowhere, so the page's list and result card are where the user reads it), `center`
(`true`: move the point to the area-weighted middle of the flat face around `tri`, the coplanar triangles
joined through shared edges, keeping the clicked point if the middle lies outside), `others`
(staged neighbours) and `remove` (retained cuts pending removal).

Python returns the geometry. The point must lie within 1 mm of the triangle’s plane. The reply
carries the mode, face class, shape, cutter `size`, effective `depth`, transform, planned `point`,
`floor`, `top`, cover, structured `insert`, `polarity`, printable `copies`, preview mesh, `instances`
transforms for other copies, `revision` and `warnings`. A block has a stable `code`. `target_z` is
the intended pause height. `pause_z` is null when `suppressed` is `not_printing`,
`existing_gcode_at_layer` or `pause_will_not_run`.

Projects without `model_settings.config` (`no_model_settings`) and bare mesh objects (`unsupported_object`)
are refused while planning, so a pocket that apply could not write is never staged.

### Moving a pocket

Moving adds no command: a moved pocket is the same `pocket.plan` request with another `tri` and `point`, so
its size, cavity, pause, cover and warnings come from the same code as a click. `center` is dropped once a
pocket is moved by hand, or it would be pulled back to the middle of the face. The first arrow key on a centred
pocket steps from the `point` of its plan, where it is drawn, not from where it was clicked.

One pocket is "in hand" on the page: the new one being placed, or a pocket of the list that was selected (a
click on its marker in the 3D view or on its row). The form, the arrow keys (0.5 mm along the face, 5 mm
with Shift, in the direction the camera shows), R (15 degrees) and a drag all change the pocket in hand.
Embedded wall slots have a fixed angle. Enter on the viewer opens the same part, face and offset
picker used without WebGL. A default ray through empty space tries a visible triangle from that
direction. Explicit offsets never move to another point. Losing WebGL cancels an active drag.

- **A click on a face always places a new pocket** and lets go of a selected one. A click on a pocket selects
  it; a click on nothing, Escape or **Done** lets go.
- **A drag** starts on a pocket (the camera controls are off while one is held) and follows the surface under
  the pointer, one raycast per frame. Between answers the page slides the preview it already has: the middle
  of its bounding box, brought onto its face, goes to the new point, turned from the old face normal to the
  new one (`anchorOf` and `slide` in `ui/src/core/pick.ts`). That is a move of Python's mesh, not a second
  source of geometry, and the next answer replaces it.
- **One `pocket.plan` is out at a time**, and while a pocket slides a new one goes at most every 100 ms. A
  change made in between is planned after that, so a drag or a held arrow key never queues requests. An
  answer that arrives during a drag is shown (shape, warnings, blocked reason) but is not final. The release
  always plans once more, and that answer stands. A request unanswered after 1.5 s no longer holds the next
  one back. **Add pocket** waits until the plan shown is the answer for where the pocket is, with no drag on and
  no plan out.
- **Letting go before the answer.** A pocket of the list let go (Escape, **Done**, another row, a click) while
  its last change is unplanned or unanswered is planned once more for its row, and the row takes that answer
  (or stays, saying why) even though the pocket is no longer in hand.
- **A blocked answer.** The page explains a blocked new pocket and disables Add. A blocked move
  restores the previous row. A failed refresh keeps the editable row marked stale and holds Apply
  until a successful retry, edit or removal. A confirmed missing preset invalidates its rows.
- **An unanswered read.** Job-scoped reads expire after 20 seconds. Loading another job cancels
  the old reads, and their late replies cannot update the new job.

Saved pockets can be marked for removal. Their name and mesh preserve identity and position,
but a fresh plan still needs a chosen source face, cover and orientation.

### Applying

The session reserves the job before planning, releases it after failure and refuses a concurrent
write with `apply_busy`. It reads settings once and checks the resolved cut and insert against the
preview revision. A mismatch returns `stale_preview` before publication. The page refreshes the
previews and waits for another Apply.

Each embedded pocket kept or added contributes to the new schedule once per printable instance.
If the saved schedule differs, **Refresh pauses** can submit empty edit lists. Unchanged projects
still reject an empty Apply. The result distinguishes placements, effective stops and suppressed
targets. Placement identity includes object, instance, pocket, insert, position and polarity.

The writer creates the temporary file exclusively and publishes by hard link or exclusive create,
trying `-2`, `-3` and so on for occupied output names. A failed cleanup becomes a warning. An
identical retry of the most recently committed request returns its saved result, even after a new
load. Other requests for the finished job return `stale_job`. During a timeout the page keeps the
request intact for retry. A late result after a new load remains separately accessible.

### Error codes

Errors reach the page as `{code, detail}`. Codes seen from the session and plugin include `stale_job`,
`bad_request`, `bad_part`, `cut_object`, `no_model_settings`, `unsupported_object`, `bad_triangle`, `bad_point`, `pocket_blocked`, `export_failed`,
`open_failed`, `unknown_command` and `internal`, plus the 3MF codes in [3mf.md](3mf.md) and the preset
codes (`no_preset`, `unknown_preset`, `bad_dimension`, ...).

The page says an error in its own words (`err.<code>`). A `detail` that is a name the user knows (a preset, an
object, a file of the project) follows the sentence. A `detail` that is the machine's own text (a Python
exception under `internal`, OrcaSlicer's error, a storage path) is never part of the sentence: it is kept as the
error's technical details, behind a disclosure on the start-up banner and a **Copy details** action on a toast,
and written to the page's console.

## Pockets and the pause rule

All coordinates are millimetres in the plate frame; world Z is print Z.

**Layer grid.** Layer tops are `first + k * height`, where `first` is the initial layer height and
`height` is the layer height (an object's own `layer_height` wins). `snap_down` and `snap_up` move a
height to the grid.

**Open pocket.** Any face. Depth is the insert thickness plus the Z clearance. The footprint is the
insert size plus the XY clearance on each side. The mesh reaches 1 mm outside the surface so the cut is
clean.

**Shapes and vents.** Every pocket leaves a way out for trapped air and spare glue; the fit of the insert is
the same as without it.

The shape is the request's `pocket_shape` or `pocket.default_shape(insert)`; `pocket.fit` sizes it, the smallest of
its kind that holds the insert plus clearance (see [pockets.md](pockets.md#pick-the-pocket-shape)).

- Hexagon (a disc's default): a hexagonal prism. The width across the flats is the diameter plus the XY clearance
  on each side (what a round pocket would measure), so the six flats locate the disc; the six corners, at
  `flat / cos 30°` across, stay open. Two corners lie on the pocket's local X, and the spin turns them. For a block
  the hexagon is the smaller of two: turned 30° (`Pocket.turned`, two flats across X holding the length) or corners
  on X (a long, thin block); between them they are the smallest at any turn.
- Rectangle (a block's default) and square: a box of the fit, with a round vent (`VENT_DIAMETER`, 1.0 mm) centred
  on each corner and running the whole depth. A vent is never wider than 90% of the box's shorter side, so two
  vents do not merge on a very narrow box.
- Circle: a 64-sided prism around the fit (`cylinder_mesh`: flat to flat equals the diameter, never undersized).
  No vents.
- Side slot (any insert on edge): a box with the same vents, except that the two corners on the wall side
  vent along the wall only. The face towards the wall stays flat, so the wall keeps the cover that was asked.

Each pocket is one closed solid (the outline of the box and its vents, pushed up), written as one negative
part. The page shows the fit (`size`) and the footprint with the corners or vents (`outer`).

**Embedded pocket, flat face.** Height is thickness plus Z clearance. On a top face the cavity ends one
cover thickness below the surface; on a bottom face it starts one cover thickness above it. The floor is
snapped to the grid on the cover side first (top face: the cavity top snaps down under the cover; bottom
face: the floor snaps up over it), so the cover is never thinner than asked, then the other end moves away
so the cavity is never shorter than the insert.

**Embedded pocket, side face.** A vertical slot behind the wall. Width is the insert's length (diameter
for a disc) plus clearance, depth is the thickness plus clearance, height is the diameter (disc) or
width (block) plus Z clearance, centred on the clicked height and snapped to the grid. The back of the
slot is one cover thickness behind the wall.

**Pause.** The target height is the cavity top plus one layer. Pockets at the same effective height
share a pause. The text is `Embedder: insert N x <label>, ...`. Counts distinguish insert identity,
dimensions and polarity.

**Blocks** (embedded only; open pockets are never blocked by these): `tilted_face`, `by_object`
(print sequence "by object", also read per plate), `no_pause_gcode`, `raft` (the object's own `raft_layers`
when set, 0 included, else the project's; the plate banner names it only when every object is rafted), `variable_layer_height`
(a layer height profile, or a layer range on the object), `instances_other_plate` (an instance of the
object sits on another plate: the part would cut it, but the pause is written for this plate only).
Also `below_bed`, `no_floor` (no printed layer under the cavity), `pause_too_low` (pause before the
second layer) and `no_layer_height`. `instances_differ` (instances differ by more than a Z rotation and a
move) blocks both modes, because one part cuts every instance.

**Fit checks.** The planner tests the rotated cutter outline, including vents, against nearby mesh
triangles clipped to the cutter depth. Open and automatic pockets require an intact floor and sides.
Manual embedded placement warns on `breaks_surface`. Automatic placement checks the bottom
outline and keeps a 1.2 mm wall between cuts and at the base edge. A smaller count or skipped
object is reported. The planner keeps the requested mode. Intersections with existing negative
parts and other staged cuts block placement and Apply.

**Warnings** include `thin_cover` (under two layers on a flat face or 0.8 mm on a side) and
`nfc_near_magnet` (gap under 10 mm using each cut’s outer reach). The proximity check includes
retained cuts and transformed additions in every printable instance. `existing_gcode_at_layer`
preserves the user command and suppresses the new pause. A retained pause ignored under
by-object printing or missing pause G-code gets `pause_will_not_run` and no insertion instructions.

**Hold advisories** (pockets from `pocket.auto_fridge` carry `fridge: true`, and optionally `magnet_grade` and `fridge_surface`; `pocket.plan` and `project.apply` re-check them): `weak_magnet_hold`, `excessive_magnet_hold` and `hold_uncertain` (open or empty mesh, or no infill or filament density in the project). All grade and surface factors are uncalibrated estimates; none is a safety guarantee.

**Face classes.** A face within 5 degrees of horizontal is flat (top or bottom), within 5 degrees of
vertical is a side face, anything else is tilted.

## Build and tests

`python3 scripts/build.py` writes `dist/embedder_any.whl` and `dist/SHA256SUMS`, and replaces the
`VERSION` placeholder in `plugin.py` with the version from `pyproject.toml`. Tests are in `tests/`:
`python3 -m unittest discover -s tests`. They use a fake `orca` module, 3MF fixtures built in the tests
and the built page in headless Chrome. Nothing talks to a real OrcaSlicer.
