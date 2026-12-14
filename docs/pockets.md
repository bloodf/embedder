# Pockets, pauses and limits

The reference for what Embedder cuts, where it puts the pause, and when it refuses or warns. The short version is in
the [README](../README.md).

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/diagrams/how-it-works-dark.png">
  <img src="../assets/diagrams/how-it-works-light.png" alt="Your project goes to Embedder, which writes a new project copy with pockets and pauses for the printer">
</picture>

OrcaSlicer 2.5 plugins work on an exported project. Your original file stays unchanged.

1. **Load project** asks OrcaSlicer to export a copy of the open project (the current plate) into the
   plugin's storage folder. Embedder reads that copy and shows the parts in its own 3D view.
2. Pick an insert and a face. Check the size, position and warnings, then press **Add pocket**.
3. Press **Apply** to write the negative parts and any pauses to a new project in plugin storage.
4. Press **Open in OrcaSlicer**. If you decline the launch or it fails, choose **File > Open Project**
   and select the path on the result card. Check that you opened the new copy before slicing.
5. Use **File > Save Project As** to keep the project outside plugin storage. Load that copy in
   Embedder to make further changes.

## Click a face, pick a size

The Embedder tab has a 3D view of the objects on the current plate. Rotate the part, choose an
insert and a pocket type, and click the face. The pocket appears in the view before anything is
written. Clearance and cover thickness are settings you can tune for your printer.

Tick **Centre on the face** to put the pocket in the middle of the flat face you click instead of at the
exact spot, which is what you want for a lid, a base or a tile. The middle is taken over the whole flat
face around the click; when that middle falls outside the face (a ring, a U shape), the clicked spot is
kept.

For keyboard placement, focus the 3D view and press Enter, or expand **Place without the 3D view**.
Choose a part if there are several, then choose the top, bottom or a side. **Place** projects onto the
part from that direction. If the centre is empty, Embedder tries a visible surface. For an exact point,
open **Offsets** and enter distances from the centre of the part along the two labelled plate axes.
An offset into empty space stays a miss. Select a row and use **Move here** to reposition it.
Use **New pocket** to start another pocket at those coordinates and leave the selected row unchanged.
These controls also work without WebGL.

The insert list counts both new and retained pockets, including open ones, for every printable instance
on the plate. Marking a pocket for removal removes its inserts from the count. Check the object,
position and N or S mark on the result card even when there is no pause.

## Embedded and open pockets

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/diagrams/pocket-types-dark.png">
  <img src="../assets/diagrams/pocket-types-light.png" alt="Embedded: the insert is sealed under a thin cover and the print pauses at the layer below the cover. Open: the pocket is open at the surface for press-fit after printing">
</picture>

| | Embedded | Open |
|---|---|---|
| Where | flat faces (top or bottom) and upright side faces | any face, including tilted ones |
| Shape | a vertical cavity, closed by the print itself | the picked shape, cut into the surface |
| Pause | yes, one layer before the cavity closes | none |
| Fit | the insert is dropped in during the pause and sealed in | pressed in after printing |

- **Embedded on a flat face:** the picked shape (by default a hexagon for a disc, a rectangle for a block). The pocket
  sits under a cover of material (1.0 mm for magnets, 0.6 mm for NFC by default).
- **Embedded on a side face:** the insert stands on edge behind the wall, in a vertical slot
  (diameter by thickness by diameter for a disc), and is dropped in from above.
- **Open:** cut along the inward direction of the face, flush with the surface.

Every pocket lets air and spare glue out, so the insert goes all the way down:

- **A disc sits in a hexagon.** It is as wide across the flats as a round pocket would be, so the six
  flats hold the disc and the six corners stay open.
- **A block sits in a box with a 1 mm round vent on each corner.** The box itself is the size of the
  block plus the clearance.
- **A side slot has the same corner vents.** The two next to the wall open along the wall only, so the
  wall keeps the thickness you asked for.

The tab shows both sizes: the fit, and how wide the pocket is with its corners or vents. A pocket added by
an older version keeps its shape until you remove it and add it again.

## Pick the pocket shape

**Pocket shape** in the form offers a circle, a hexagon, a square and a rectangle. The insert sets the default (a
disc gets a hexagon, a block a rectangle, as above); pick another and Embedder keeps it for that preset, so it comes
back the next time you choose the preset. A custom size uses the shape you pick for as long as it is in the form.

Each shape is the smallest of its kind that holds the insert with the XY clearance (0.2 mm by default) on every side:

| Shape | Measured | Round insert (diameter d) | Block (l x w) | Vents |
|---|---|---|---|---|
| Circle | diameter | d + 2 x clearance | the block's diagonal, (l + 2c) by (w + 2c) | none |
| Hexagon | across the flats | d + 2 x clearance: the six flats hold the disc | the smallest hexagon that holds it: usually turned so two flats hold the length, max(l', (l' + sqrt(3) w') / 2) with l' = l + 2c, w' = w + 2c; a long, thin block lies along the corners instead, max(w', (sqrt(3) l' + w') / 2) | the six corners |
| Square | side | d + 2 x clearance | the longer side plus clearance | a 1 mm round vent on each corner |
| Rectangle | width x length | d + 2 x clearance each way (a square) | (l + 2c) x (w + 2c) | a 1 mm round vent on each corner |

A hexagon is the default for a round insert because it fits it exactly as a round pocket would, and its corners
let air and glue out. Pick the circle for a clean round hole; nothing vents it.

**Dimensions** shows the fit in the shape’s own terms, plus the width across corners or vents.
Depth measures the recess in the part. An open cutter extends 1 mm beyond the surface to make
a clean opening. This extra length does not increase the depth. **Rotation** and R turn the pocket
about its axis. An embedded side slot follows the wall, so its shape and angle are fixed. Choose
**Open** or a flat face to use those controls again.
Deleting one of your presets also forgets the shape picked for it; Embedder keeps the 500 most recent picks.

## The pause

For an embedded pocket the cavity floor and top are snapped to the layer grid, and the pause goes on
the first layer above the cavity top, so it runs just before the cover starts. Pockets that end at the
same height share one pause. The pause is OrcaSlicer's own per-layer pause: you see it on the layer
slider in the preview, and the printer runs the profile's pause G-code (`machine_pause_gcode`). Embedder
never picks M600 or any other command itself.

Check the schedule on the result card and verify it on the layer slider. Embedder preserves your
layer commands. A command at the target height suppresses the new pause. No insertion instruction
is shown for an object that will not print or for a pause that the selected print sequence or printer
profile cannot run. Check commands near the target height in OrcaSlicer before printing.

## Built-in insert presets

- **Disc magnets** (diameter x thickness, mm): 3x1, 4x2, 5x1, 5x2, 5x3, 6x2, 6x3, 8x2, 8x3, 10x2,
  10x3, 10x5, 12x3, 15x3, 20x3
- **Block magnets** (length x width x thickness, mm): 10x5x2, 10x5x3, 20x10x2, 20x10x5
- **Round NFC stickers** (diameter, 0.4 mm deep): 10, 13, 20, 22, 25, 30, 38 mm
- **NFC coins:** 25x1 and 30x2 mm
- **NFC card:** 85.6 x 54 x 0.9 mm
- **Hex nuts** (across flats x thickness, mm, hexagon pocket): M3 5.5x2.4, M4 7x3.2, M5 8x4, M6 10x5
- **Square nuts** (side x thickness, mm): M3 5.5x2.4, M4 7x3.2, M5 8x4
- **Your own:** any disc or block, saved by name and kept between sessions

## Warnings and limits

Embedded pockets are blocked, with the reason shown, when:

- the print sequence is "by object" (OrcaSlicer ignores layer pauses in that mode)
- the printer profile has no pause G-code
- the object prints on a raft (its own Raft layers when set, 0 included, else the profile's), or it has variable
  layer height or layer ranges
- copies of the object sit on another plate (the pause is written for one plate)
- the face is tilted (open pockets still work there)
- the pocket would reach below the bed, would have no printed layer under it, or the pause would fall
  before the second layer

When the object's copies differ by more than a Z rotation and a move, no pocket is offered at all: one
negative part cuts every copy.

An open recess needs a solid floor and sides. Embedder also checks the cut against other staged
pockets and negative parts, including holes and retained pockets. Removing a conflicting pocket
frees its space. For a manually placed embedded pocket, check any warning about crossing the
surface or leaving a thin cover (less than two layers, or under 0.8 mm at a side wall).

An NFC tag near a magnet may fail to read. The proximity warning checks a 10 mm gap between
pockets across printed copies and includes retained magnets and tags that Embedder can identify.
Older custom pockets saved without dimensions may lack that information.

**Fridge magnets on the bottom** keeps the selected pocket type and polarity. It checks the rotated
outline, corners and vents, leaving a 1.2 mm wall at the base edges and between cuts. A thin tile
may have no suitable position. **All objects** reports objects it skipped and any shortfall. Inspect the
actual staged count before applying.

Fridge magnets from the auto buttons are sized from an uncalibrated estimate of the part's weight and the magnet's pull. Embedder warns when the magnets that fit may not hold the model, when the pull is very high, and when the estimate is uncertain (open or empty mesh, or infill or filament density missing from the project). This is advice only: test the hold yourself.

Things to know:

- **Magnets can jump.** A magnet may snap to a steel nozzle or the print head. Put each magnet in with
  the right side up (check the pole before you place it), and look before you resume the print.
- **Changing layer height moves the layers.** Load the changed copy again. If the pause schedule
  changed, press **Refresh pauses** and open the new copy to verify the updated heights.
- **Cut objects with connectors** and **bare mesh objects** without a parts list are not supported, and
  neither is a hand-made 3MF without OrcaSlicer's part list (`model_settings.config`). Embedder says so when
  you click, before anything is written. Save the project from OrcaSlicer once to add the part list.
- **Cleanup protects edits.** The newest copy per project, files in use, changed files and copies
  without a verifiable original write time stay in storage. Apply cleans up eligible copies older than
  30 days or beyond the ten most recent eligible copies. **Settings > Old project copies** lists
  unverifiable files separately for manual review. **Clear old copies** rechecks the confirmed files
  and skips any that changed or came into use.
- **One copy per load.** If Apply times out, retry the same request. A late result for a project you
  left appears separately. If the fit changed in another window, check the updated previews before
  applying again. A failed preview stays on the list for editing or retry.
- **On Linux**, **Open in OrcaSlicer** may start a second OrcaSlicer window. Check the project name
  before slicing, or open the saved path through **File > Open Project**.
- Embedder's pockets and pauses are marked (the part names start with "Embedder", the pause text with
  "Embedder:"). Loading a project that already has them lists them so you can remove or re-apply them.
  Pockets and pauses you made by hand are left alone.
