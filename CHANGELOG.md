# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.15.1] - 2026-12-29

### Changed
- Updated the plugin icon in the tab, app bar, listing, screenshots and brand kit.

## [0.15.0] - 2026-12-16

### Added
- Start a pocket with Enter in the 3D view. Choose the part, face and optional offsets with or without WebGL.
- Use **Refresh pauses** to save a changed schedule without adding or removing a pocket.
- Review each printed insert by object, position and polarity in the result, including open pockets.

### Fixed
- Cleanup checks each copy against the original file contents, even if the edit preserved its size and date. Copies from older versions without a checksum stay available for manual review.
- Export preserves custom layer commands and the component hierarchy in compact projects.
- Automatic fridge placement accounts for corners, vents, other cuts and the base edges. It keeps
  the chosen mode and polarity and reports any objects or magnets that did not fit.
- Open pockets need a floor and sides. Dimensions show the actual recess depth. Embedded wall
  slots have a fixed angle.
- Changed fits require a fresh preview. Interrupted previews keep the staged edits for retry.
  Retrying a timed-out Apply recovers the saved copy without writing it again.
- Pause instructions exclude user-command conflicts, unprinted copies and ignored pauses.
  NFC warnings include identifiable retained inserts and shared copies.
- Saved sizes keep their names, kinds and dimensions. Hex nuts use the distance across flats.
- **Apply** saves a copy. Use **Open in OrcaSlicer** to open it, or use the path shown if opening fails.

### Changed
- Shared Orca UI foundation 6.0.0: the page's controls are the foundation's own, on Tailwind CSS 4 and Reka UI, in place of PrimeVue. They are meant to look and work as before, and there is nothing to set. The page now needs a web view from 2023 or later (Chrome 111, Safari 16.4 or newer).

## [0.14.0] - 2026-12-14

### Please test
- Pick an NFC tag or a nut, then look at Fridge magnets on the bottom: the buttons wait and say to choose a magnet.
- Stage a pocket and press Load project again in the top bar: it asks first, and Keep my pockets keeps them.
- Press Open in OrcaSlicer for the first time and answer No to OrcaSlicer's question: the page says so and shows where the copy is.
- Open an applied copy, change it and save with File > Save; Settings > Old project copies no longer counts it.
- Make your own nut of shape Disc and place it with a circle pocket: the pocket clears the nut's corners.
- Set Raft layers to 0 on one object of a project that prints a raft. Check embedded pockets work on that object and the pause lands on the layer above the cavity.
- Load an applied copy whose embedded pocket can no longer pause (for example after turning a raft on). Check its row says why and Apply waits until you mark it for removal.
- Press 4 under Fridge magnets on a small base. Check the pockets never overlap and the page says when fewer fit.
- Place a pocket by hand on the bottom, then press a Fridge magnets button. Check your pocket stays.

### Changed
- Fridge magnets on the bottom works with magnets only: with an NFC tag or a nut in the form the buttons wait and say why (EMB-008).
- Load project again in the top bar asks first when pockets are staged or marked for removal (EMB-012).
- A nut of shape Disc, built in or your own, is a hex nut measured across flats: the field says Across flats and every pocket shape but the hexagon clears its corners (EMB-014).
- The docs no longer say the polarity mark shows at the printer's pause: OrcaSlicer 2.5 does not show the pause text, so the mark is in the pocket list and on the result (EMB-006).
- README and SECURITY.md explain OrcaSlicer's prompt to start a program (Open in OrcaSlicer) and what the Orca Cloud security summary flags and why (EMB-010, EMB-011).
- Docs: the module table lists `mesh.py`, the language lists name all eight choices, the release workflow uses Node 26.
- A test keeps every Python file of the wheel under the 150 kB Orca Cloud review limit.
- Shared Orca UI foundation 5.27.0 (vendored mesh.py keeps serving other plugins' requests when one of them fails, and ignores malformed registry entries).

### Fixed
- A No to OrcaSlicer's prompt to start a program now says so and shows where the copy is, instead of a generic failure (EMB-010).
- An applied copy you saved over with File > Save is never deleted by the clean-up or by Clear old copies; the confirm and the result card say so (EMB-013).
- An object's own Raft layers of 0 now lifts a project raft for that object, as in OrcaSlicer: embedded pockets work there and a kept one applies. The plate banner names the raft only when every object on the plate prints on one.
- A kept embedded pocket that can no longer get its pause now says why on its row as soon as the project loads, and Apply waits until it is marked for removal, instead of failing only at Apply.
- Apply now warns when a kept embedded pocket's pause will never run (print sequence By object, or no pause G-code), instead of listing it like a working pause.
- Fridge magnets with a fixed count no longer stack pockets on one spot or overlap them on a small base: fewer are placed, at least a pocket width and a wall apart, and the page says so.
- Fridge magnets now replace only the pockets an earlier press placed, on the objects it placed on; pockets placed by hand on the bottom stay.
- Planning a pocket no longer scans the mesh of every other staged pocket, so moving a pocket and changing a setting with many pockets staged is much faster.
- A control character in a preset name no longer writes a copy that neither Embedder nor OrcaSlicer can open; such characters are dropped from the name.
- Apply with nothing to add or remove is refused, a pocket marked twice for removal counts once, and a copy parked off every plate no longer blocks embedded pockets.
- The 3D view hands over to the numeric placer, with its note, when the WebGL context is lost, instead of staying blank.
- The page follows OrcaSlicer's language again: it is read from the app info, since OrcaSlicer 2.5 no longer has the old language attribute and the page fell back to the system language.
- Wording: the type error and the empty page now mention nuts, the raft reason fits an object's own raft, and Chinese uses one word for embedded.

### Follow-ups
- A copy-list or printable checklist of the pauses (Z, insert, count, polarity) on the result card (EMB-006).
- Drop the plugin mesh from Embedder and replace the process checks with lock files, to lower the Orca Cloud rating (EMB-011).

## [0.13.3] - 2026-12-11

### Please test
- Change a setting and press Apply straight away. Check Apply waits for the save and the pockets use the new setting.
- Delete a preset while pockets made with it are in the list. Check those pockets go and the form leaves the deleted preset.
- Set a raft on one object only, or a variable layer height, with an embedded pocket kept from an earlier Apply. Check Apply refuses and names the object and the reason.
- In Russian, check sizes show mm, KB and MB in Russian letters.

### Changed
- Shared Orca UI foundation 5.26.1 (vendored mesh.py only takes its data folder from inside OrcaSlicer's data directory).

### Fixed
- Apply waits for a settings change from the first keystroke until it is saved and the staged pockets are planned with it, and for a preset delete on its way. A settings save never goes out while Apply runs.
- Two settings changes planned side by side: the staged pockets keep the newer settings.
- Apply reads the settings once, so a save from another window cannot mix two settings in one copy.
- Apply refuses to move the pause of a kept embedded pocket on an object with a variable layer height, where it would land after the cavity closed. Remove that pocket, or turn the variable layer height off.
- Apply also refuses to rewrite the pause of a kept embedded pocket when its object can no longer take embedded pockets (a raft, an unknown layer height, copies scaled or tilted differently, copies on another plate, a variable layer height), instead of writing the pause in the wrong place or dropping it. The error names the object and the reason.
- Try again after a failed settings save keeps Apply waiting until the save and the replan are done.
- A pocket removed from the list while a preset delete plans the list again no longer leaves the pockets made with the deleted preset behind; the list is planned again as it stands.
- After a preset delete, the form always leaves the deleted preset, also when a settings change planned the list over it.
- A raft set on one object only (Objects > Support > Raft layers) now blocks embedded pockets on that object, as a project raft does, and Apply refuses to keep an embedded pocket there.
- A settings save that failed keeps the edit when the settings come in again (a preset deleted, a pocket shape kept), so Try again still sends it. Setting the value back clears the failure.
- Auto fridge pockets worked out while the settings changed or their preset was deleted are planned again when they come; pockets of a deleted preset go.
- Placing a new pocket, or loading the project again, while a preset delete is still planning the list no longer leaves the form on the deleted preset.
- A failed Load project again while an object's meshes were loading picks that load up again instead of leaving the 3D view empty.
- Saving settings retries while another reader holds the file on Windows; a failed backup copy no longer fails the save.
- Russian shows mm, KB and MB in its own letters.

## [0.13.2] - 2026-12-10

### Please test
- Apply pockets on a project, change the layer height, then apply the pockets again. Check that the pause lands on the layer that closes the cavity.

### Changed
- Shared Orca UI foundation 5.26.0 (vendored mesh.py retries a file replace Windows refuses).

### Fixed
- Pockets kept from an earlier Apply pause at the first layer that closes them after the layer height changes, not at the layer worked out for the old height.
- A project whose name contains `.reader-` is no longer taken for a leftover copy, so its new copy is not deleted straight after Apply.
- Removing an existing pocket names it by object and part, so a part with the same id in another object is never removed.
- Auto fridge magnets on a beveled bottom face sit on the face instead of failing to place.
- Built-in hex nuts in a circle, square, rectangle or slot pocket are sized across their corners, so they fit.
- A built-in hex nut placed behind a side face gets a slot that clears its corners.
- Saving settings, presets and the page language no longer holds up OrcaSlicer while another window saves.
- Locked settings and an auto fridge with no free spot now say so, in every language.
- A settings change made while another save was out no longer writes back over a setting changed in another window.
- With nothing staged, changing a setting plans the pocket in hand again.
- Auto fridge results that arrive after a reload or Apply are dropped instead of being added to the new project.
- While another object loads, the previous object is cleared and cannot be clicked.
- The pause and insert summaries skip objects that are not printed and keep N up and S up magnets apart. Preset sizes in Settings show two decimals.
- Deleting a preset drops every staged pocket made with it, including the selected one, instead of re-planning that one with another insert.
- Pockets cannot be changed, and presets cannot be deleted, while Apply writes the copy.
- Apply waits for auto pockets and for staged pockets being planned again, so the copy gets the pockets as they are now.
- A cleared custom size field is marked and never sent.
- The settings writer thread starts with the first save, not when the plugin is imported.

## [0.13.1] - 2026-12-09

### Changed
- Shared Orca UI foundation 5.24.0, which adds Russian to the shared screens.
- The page now carries its script compressed and unpacks it when it opens, so it stays well under the size OrcaSlicer's WebView2 on Windows can show (543 kB instead of 1.39 MB). It no longer bundles the fflate library. Nothing changes in what the plugin does and there is nothing to set.

## [0.13.0] - 2026-12-09

### Added
- Russian (ru) translation. Embedder follows OrcaSlicer when it runs in Russian (`ru_RU`), or pick **Русский** under **Settings > General**. Every screen is in Russian, millimetres are written with a decimal comma (2,5 mm), and counts use Russian's three plural forms (1 карман, 2 кармана, 5 карманов).

## [0.12.7] - 2026-12-08

### Changed
- Shared Orca UI foundation 5.23.0, and the panel is built with Vite 8.4.2. Nothing changes in what the plugin does and there is nothing to set.

## [0.12.6] - 2026-12-07

### Changed
- Shared Orca UI foundation 5.22.5. Fixes in its plugin mesh: two updates to a plugin's entry at the same moment no longer lose one of them. Nothing else changes in what the plugin does and there is nothing to set.

## [0.12.5] - 2026-12-07

### Fixed
- Clearing old copies no longer deletes a copy another OrcaSlicer window has loaded. Loading a copy now leaves a small note next to it while that window runs.
- Apply waits until a change to a staged pocket is planned, so the new copy gets the pocket where it was moved, not where it was before.
- An Apply that finishes after another project was loaded no longer shows its result over that project or clears its staged pockets.
- Applying a copy again keeps the polarity of its magnets (N up, S up) in the pause message.
- An instance set to not print no longer counts in the inserts to have ready or in the pause message.
- A preset that is gone is no longer named by its internal id in the error message.

## [0.12.4] - 2026-12-06

### Changed
- Shared Orca UI foundation 5.22.3 (the shared Orca UI that all the plugins use). Nothing changes in what Embedder does and there is nothing to set.

## [0.12.3] - 2026-12-05

### Changed
- Shared Orca UI foundation 5.22.1 (the shared Orca UI that all the plugins use). Nothing changes in what Embedder does and there is nothing to set.

## [0.12.2] - 2026-12-05

### Changed
- Shared Orca UI foundation 5.21.3 and its plugin mesh module, which fixes how another plugin's old presence file is read. Embedder doesn't read presence files, so nothing changes in what it does.

## [0.12.1] - 2026-12-05

### Changed
- Shared Orca UI foundation 5.21.2, with its slim plugin mesh module (the same code without comments, generated by the foundation). The mesh no longer has code that reads OrcaSlicer's `.install_state.json` files. Embedder never called that code, and a test now checks that loading, the beats, a request from another plugin and unloading open no file.

## [0.12.0] - 2026-12-04

### Added
- Embedder joins the plugin mesh, so the other bloodf plugins in the same OrcaSlicer can see it is loaded, and its version. It publishes a small entry in memory only: no file, and no new permission.

### Changed
- Shared Orca UI foundation 5.20.0 (no visible change on this page).

## [0.11.16] - 2026-12-04

### Fixed
- On Windows, a copy another open window may still use is kept when its process can't be checked. A failed exit-code read used to count as "ended" and let the copy be deleted.
- A project with a transform that is not a finite number (NaN or infinity) on a build item or a part is refused as damaged, instead of loading with NaN in every mesh of the object.

## [0.11.15] - 2026-12-04

### Fixed
- A settings save never writes without the lock the other OrcaSlicer windows take. Before, a save that waited 2 s for the lock wrote anyway and could undo another window's change. The lock is now held by the operating system (a file lock), so a window that closed or crashed has always let go of it. Only a window that is still open and hangs can hold it: the save then fails after 5 s, the log says why, and the page says it was not saved (the Settings page offers Retry).

## [0.11.14] - 2026-12-04

### Fixed
- Copies of an object turned about the bed's vertical axis, with the object lying on its side, now take embedded pockets. A copy turned about its own tilted axis, whose pocket would print tipped over, is refused instead of allowed. A flattened copy is refused instead of causing an internal error.
- Adding a pocket while removing the first part listed for an object (an Embedder pocket moved to the top in OrcaSlicer) no longer writes a project OrcaSlicer can't read.
- Presets saved or deleted in two OrcaSlicer windows at once both stay: the list is read and written under one lock.
- Listing old copies no longer fails when another window deletes one at that moment.
- A project with a vertex that is not a finite number is refused as a broken mesh, instead of loading and spreading NaN into the view and the pockets.

## [0.11.13] - 2026-12-04

### Changed
- Shared Orca UI foundation 5.19.5 (no visible change on this page).

## [0.11.12] - 2026-12-04

### Fixed
- Clear and the clean-up after an apply again remove old copies from an earlier OrcaSlicer session right away. Each applied copy now records which OrcaSlicer process wrote it (`<copy>.owner`). A copy whose process has ended may go at once; only a copy of another window that is still running, or one whose writer is unknown (copies made before this version), waits a week.

## [0.11.11] - 2026-12-04

### Fixed
- A pocket shape picked for a preset in one OrcaSlicer window is no longer undone by a pick in another: the page sends only the pick, and the plugin lays it over the shapes already kept.
- Deleting old applied copies (after an apply, or with Clear) no longer removes a copy another window may have open: another window's copies are left alone until they are a week old.

## [0.11.10] - 2026-12-04

### Fixed
- Two OrcaSlicer windows open at once no longer overwrite each other's settings: each save re-reads the file under a lock and changes only what it was given, each writer uses its own temporary file, and a window sees a preset or setting the other one saved.
- A settings file that no longer parses falls back to the last saved copy (`settings.json.bak`) instead of quietly resetting every setting and preset.
- Loading a project in one window no longer deletes the project copy another window is working on; job folders a crashed window left behind are cleaned after a week.
- The tab icon is written whole, so another window never reads it half-written.

## [0.11.9] - 2026-12-04

### Fixed
- A project whose printable area lists a point without a Y value loads, as if it had no printable area, instead of failing with an internal error.
- A settings file with a whole number too big for a float no longer makes every command fail; the value is ignored like any other invalid one.
- Placing bottom magnet pockets with a cover that is not a number is refused as a bad request instead of an internal error.

## [0.11.8] - 2026-12-03

### Changed
- Vue 3.5.47 (no visible change). The page tests use the shared Chrome launcher from ui-foundation 5.18.1.

## [0.11.7] - 2026-12-02

### Changed
- Shared Orca UI foundation 5.17.1 (no other visible change on this page).

### Fixed
- One scroll per view: in a narrow window the plan under the form (its warnings) no longer scrolls inside the scrolling page, and in a window 640 px tall or less the form and the pocket list grow with the page instead of scrolling inside it.

## [0.11.6] - 2026-12-02

### Changed
- Shared Orca UI foundation 5.16.0: Settings is centred on wide windows, secondary buttons have a visible edge in the light theme, and the foundation's own Close labels follow the page language.
- Pocket warnings, fridge-magnet hold advisories and the note under the plan now use the same banner as every other notice on the page.
- **Dimensions** under the plan uses the shared disclosure.
- The **My presets** empty state reads as a short title with the hint under it.
- README and Orca Cloud screenshots re-rendered from the current page.
- Vue plugin for Vite 6.1.1 (build dependency update).

### Fixed
- After **Apply**, the bar no longer shows a "Copy written" chip that was cut off on narrow windows; the success banner already says it.
- Nuts have their own colour in the 3D view and in lists, in both themes.

## [0.11.5] - 2026-12-02

### Changed
- Shared Orca UI foundation 5.15.3 (dependency update; no visible change on this page).

## [0.11.4] - 2026-12-01

### Added
- **Verifiable release wheels.** Each release wheel now carries a GitHub build provenance attestation, so you can check that a downloaded `embedder_any.whl` was built by this repository's release workflow: `gh attestation verify embedder_any.whl -R bloodf/embedder`.

### Changed
- Vue plugin for Vite 6.1.0 (build dependency update; no visible change on this page).

## [0.11.3] - 2026-12-01

### Changed
- Shared Orca UI foundation 5.14.4 (dependency update; no visible change on this page).

## [0.11.2] - 2026-12-01

### Changed
- Shared Orca UI foundation 5.14.2. Once OrcaSlicer was asked to open the new copy, the button reads **Open again** and is no longer the main action, and the line under it is said as a state: waiting for OrcaSlicer, or a warning when OrcaSlicer could not be started.

### Fixed
- The page tests are reliable with parallel workers. Chrome slowed down the timers and animation frames of every tab but the newest (a 10 ms timer took about 400 ms), the software-WebGL scenarios competed for the CPU, and a drag waited for the page to settle between its steps; under load, a drag could take longer than the page's own 1.5 s plan timeout and send a second plan. Tabs now run in real time, the 3D scenarios run in one lane of their own, and the steps of a drag or a held key follow each other without waiting.

## [0.11.1] - 2026-11-28

### Fixed
- Page tests that failed in the publish workflow of 0.11.0 (a toast offset and a Chrome ResizeObserver note); 0.11.0 has no Orca Cloud build, this release carries the same changes.

## [0.11.0] - 2026-11-28

### Changed
- **The pocket you just placed stays on screen.** After a click on a face, what goes in, where the print pauses, the cover, any warnings and **Add pocket** sit at the bottom of the form, which now scrolls inside its own panel. They used to end up below the window edge. The warnings come first, **Add pocket** turns into the main button once the pocket can be added, and the pocket's size, position and cavity are behind **Dimensions**.
- **Form, 3D view and list fit one screen** from 860 px wide. In two columns the list sits under the 3D view next to the form, so the staged pockets and **Apply** are in sight while you place. A banner above the panels no longer pushes their bottom edge out of the window.
- **Fridge magnets on the bottom** moved from the form to the pocket list, where its pockets appear. The buttons read `Auto`, `1`, `2`, `4`, and **All objects** is a tick box.
- **One hold warning per object.** The advice about magnet hold shows once above the list, naming the object, and each pocket it covers carries a small mark. It used to repeat as four lines on every row. The warnings are shorter.
- **Pockets are numbered** in the list and on the model, so two pockets of the same insert can be told apart.
- **The result names the project, not the file.** After Apply the page says "2 pockets added to a new copy of Fridge tile" and shows when the copy was saved. The file name with its time stamp and the storage folder are gone; the path appears only when OrcaSlicer cannot be asked to open the copy, and **Copy path** copies it without showing it. The pause line is written in the page language ("2 pcs Ø6 × 3 mm disc") instead of the comment that goes into the G-code. **Load project again** is on the result card too.
- **Settings are one page and save by themselves.** The six pages became four sections (Pockets, My presets, Old project copies, General) with no list to pick from. A change is saved a moment after you make it and a line at the bottom says "Saved", or "Couldn't save" with **Retry**. Save and Discard are gone. Preset sizes read as they do in the insert list ("20 × 10 × 3 mm block").
- **Errors are said in plain words.** "Embedder could not start" now says what to do, and what Python reported is behind **Technical details** with a copy button. A failed command says "Embedder ran into an unexpected problem" and offers **Copy details**. **Load project** is off while Embedder has not started.
- **No banner for quick commands.** "Still working: …" shows only when a command has been out for more than half a second, and never for the background reads of the preset list and the old copies. It used to flash at the top of the page on every command and push the page down.
- Pockets already in the project are rows with a bin and **Undo** instead of "Remove …" tick boxes, and they come first while nothing is staged.
- A custom size is the last choice of the insert list (**Custom size…**) instead of a tick box under it.
- Wording: "Pocket type" for Embedded/Open, "Polarity mark" (with a note that it does not change the pocket), "Load project again", "Cancel" in dialogs, "2 pcs" instead of "2 ×" next to a size, and the banner for a plate where embedded pockets are off reads as one sentence.
- The bar shows a state chip only while loading, when Embedder is not ready or after a copy was written. The hint in the 3D view sits on a plate of its own and leaves once a pocket is staged. Without the 3D view, the place form is as tall as its one row.

- Shared UI 5.14.0: the result uses the shared saved-copy card (with **Copy path**), Settings its one-page layout, the lists its rows, and the banners its delay and **Technical details**. Toasts now sit bottom-right.

### Fixed
- With pockets already in the project and nothing staged, the list's footer text ran through the "Embedder pockets in the project" heading in a 900 px tall window.
- "pause at Z 3.80 mm" no longer breaks between "Z" and the number.
- The footer of the list no longer reads "0 pockets to add, 0 to remove".
- A long project name no longer cuts the "Settings" tab short in a narrow window.

## [0.10.3] - 2026-11-28

### Changed
- Shared UI 5.13.1 with PrimeVue 5.0.6.

## [0.10.2] - 2026-11-28

### Changed
- Shared UI 5.13.0.

### Documentation
- The fridge magnet settings are in the architecture notes, the `auto_fridge` count range reads `1`..`8`, and the Portuguese README has the same Install steps as the English one.

## [0.10.1] - 2026-11-25

### Changed
- Shared UI 5.12.0.

## [0.10.0] - 2026-11-24

### Added
- **Magnet hold estimate** for auto fridge magnets: Embedder estimates how heavy the part is (from its volume, infill and filament density) and how much the magnets can hold through the cover, then adds magnets when it needs more. Larger counts go in an even grid. Pick the magnet grade (N35, N42, N52 or ferrite) and the fridge surface (steel, stainless or board) in the new Fridge magnets section of Settings. It is a rough estimate, not a guarantee: a warning shows when the magnets that fit may not hold the part, when they pull hard enough to crack the cover or scratch the fridge, or when the model or settings are missing something the estimate needs. Thanks @plbogen2 (#55).

### Fixed
- On Windows, applying again to a copy Embedder already made could fail with "No such file or directory" when OrcaSlicer's plugin folder is deep, because the file name kept growing past the 260-character path limit. The copy's name no longer repeats old Embedder suffixes and is shortened to fit; if no name fits, Apply says the storage folder path is too long. Thanks @plbogen2 (#56).

## [0.9.0] - 2026-11-22

### Added
- **Hex and square nut presets** (M3 to M6 hex nuts, M3 to M5 square nuts) and a "Nut" kind for your own sizes, so a nut can be trapped inside a print. Thanks @plbogen2 (#49).
- **Polarity note** for magnet pockets: mark a magnet "N up" or "S up" and the note shows in the pocket list and in the pause message, so you put each magnet in the right way round. Thanks @plbogen2 (#50).
- **Auto all objects** next to the auto fridge magnet buttons: places the bottom magnet pockets on every object of the plate in one click. An object printed more than once is planned once, since its pockets go into every copy. Thanks @plbogen2 (#51).

### Changed
- Shared UI 5.10.0.
- Auto fridge magnet keeps pockets away from the edge of the bottom face and, when a pocket would break through the surface, tries nearby solid spots before falling back to an open pocket. Thanks @plbogen2 (#48).
- Placing a pocket on large models is faster: finding the middle of a flat face and checking whether a pocket breaks the surface do less work. Thanks @plbogen2 (#47).

## [0.8.0] - 2026-11-22

### Added
- **Auto fridge magnet (bottom)** (`Auto`, `1×`, `2×`, `4×`) in the pocket form: finds the bottom of the selected object and stages symmetric magnet pockets there in one click. Thanks @plbogen2 (#45).

## [0.7.1] - 2026-11-21

### Changed
- Shared UI 5.6.2: fixes from the shared Orca UI foundation.

### Fixed
- An embedded pocket kept from an earlier Apply gets its pause at the right layer again. Its top was read back a hair too high, so on many heights the pause came one layer late, after the layer that closes the pocket.
- Placing and dragging a pocket, and loading the meshes of a big model, no longer freeze OrcaSlicer: that work now runs off its main thread.
- A project on plate 2 or later is refused when its printable area is unknown, instead of placing every object and pocket in the wrong spot.
- Choosing an object whose mesh is already loaded, while another one is still loading, no longer shows that object as loading or failed.
- A project whose extruder setting holds an unusual character is still written as a valid file.

## [0.7.0] - 2026-11-21

### Changed
- Shared UI 5.6.1: the page now takes the shared Orca UI foundation from its own repository; no visible change.

### Fixed
- A Load project that fails (OrcaSlicer does not write the copy, or the copy can't be read) no longer leaves the project on screen dead. It keeps working, where every click used to fail asking for another load.
- Big meshes reach the 3D view much faster, and OrcaSlicer no longer freezes while they are sent: each piece of a mesh used to copy the whole mesh first.
- A project with a broken mesh (a negative corner number, or a point outside a mesh) is refused as a broken file instead of failing with an internal error.
- A pause list without a plate number is read and rewritten as plate 1, so Apply no longer adds a second plate 1 list next to it.
- Apply no longer fails with an internal error on a project holding an empty Embedder pocket.
- The success banner and the Settings copy messages agree with their counts ("1 pocket added", "1 old copy"), in every language.

## [0.6.3] - 2026-11-20

### Fixed
- Activating the plugin no longer makes OrcaSlicer ask for the Python audit event "open" with no file named. The tab icon module is now loaded with the plugin, so OrcaSlicer no longer sees a write to its Python cache without a path, which it can only show as a permission prompt with no target.
- Where file links are not supported, the copy of the project is written through its path, so OrcaSlicer can show which file a prompt is about.

## [0.6.2] - 2026-11-20

### Changed
- The page ships in the plugin as a plain `embedder/app.html` file next to the code, instead of a long string inside a Python file. Nothing changes in OrcaSlicer.

## [0.6.1] - 2026-11-19

### Fixed
- Fit in the 3D view now sees the whole part in a view taller than wide. It went by the view's height alone, so a narrow view cut the part at the sides.

## [0.6.0] - 2026-11-19

### Changed
- New look on the shared Orca UI foundation 5.0.2: the page uses OrcaSlicer's own greys, with its teal for Apply, the chosen option, focus and the pocket being placed. Embedder's teal is now only on its mark. The plan of a pocket is a plain grey block (amber when the pocket cannot be made), and the 3D view sits on a neutral grey.
- The notes under Pocket shape, Pocket, Centre on the face, the list of pockets and the pockets already in the project are behind an (i) beside each label. Why a control is off still shows under it.
- In a narrow window the name, the state and Load again stay on one line above the tabs.
- The README and Orca Cloud pictures show the new look, in English and Brazilian Portuguese.

## [0.5.0] - 2026-11-18

### Changed
- Settings is split into pages. In a narrow window the list of pages opens one page at a time, with a Back button. A link into Settings opens the right page, opening Settings on its own brings back the page you used last, and a page with a value to fix is marked in the list.

## [0.4.3] - 2026-11-17

### Added

- Pick the pocket's shape: **circle**, **hexagon**, **square** or **rectangle**, each with its icon, under **Pocket shape**
  in the form. A disc still starts in a hexagon and a block in a rectangle; a shape you pick is kept for that preset and
  comes back the next time you choose it. Each shape is the smallest that holds the insert with the XY clearance: a
  circle is the diameter (a block's diagonal), a hexagon is measured across its flats (a block's hexagon is the
  smallest that holds it, usually with two flats along its length), a square takes the longer side. The plan shows the size in the shape's own terms, for example "6.40 mm across flats · 3.20 mm deep". The
  shape turns with **Rotation**. Embedded on a side face the insert stands in its slot, so the picker is off there
  and says why. Requested by @bloodf.

## [0.4.2] - 2026-11-17

### Added

- Polish (pl) translation. Thanks to @xtronets for asking (u1control#20). Embedder follows OrcaSlicer when it runs in
  Polish (`pl_PL`), or pick **Polski** under **Settings > Language**. Every screen is in Polish, millimetres are
  written with a decimal comma (2,5 mm), and counts use Polish's three plural forms (1 obiekt, 2 obiekty, 5 obiektów).

## [0.4.1] - 2026-11-17

### Changed

- The plugin icon is the new brand tile. The Embedder tab in OrcaSlicer shows the store tile instead of the white
  line mark.
- The page fills the whole tab at every height, also after the window is resized: no more grey under a short page.
- Settings are tabs: one section at a time, and the save bar stays on screen at any window height.
- Notifications appear bottom-left and each one can be closed; warnings and notices on the page can be dismissed.
- Notifications wait while OrcaSlicer is in another tab or app; errors stay until closed.
- A closed notice shows again when its problem goes away and comes back, when the plugin fails to start again, and for every new copy written.

## [0.4.0] - 2026-11-16

### Added

- Pockets can be moved in the 3D view. Drag a pocket and it slides over the surface under the pointer, turning to
  the face it is on; the camera stays still while you drag. When you let go, the pocket is worked out again for
  that spot (size, cavity, pause layer, cover and warnings), the same way as after a click. Escape during a
  drag puts it back.
- Click a pocket in the 3D view, or its row under **Pockets to add**, to select it. The form then shows that
  pocket and changes it in place: insert size, pocket type, rotation, cover and **Centre on the face**. Press
  **Done**, Escape or click beside the part to let go of it. A click on a face still places a new pocket.
- With a pocket selected and the 3D view focused, the arrow keys move it 0.5 mm along its face (5 mm with
  Shift), R and Shift+R turn it 15°, and Delete removes it. A screen reader hears the new position.
- While you drag, the pocket turns amber when it has a warning and red where it cannot be made, and the panel
  says why. A new pocket left on such a spot stays there, marked, as it would after a click. A pocket that is
  already on the list goes back to where it was, and the pocket panel gives the reason.
- The pocket panel shows where the pocket is on the plate (X, Y, Z) and how far it is turned.
- The page speaks Spanish, German and Simplified Chinese next to English and Brazilian Portuguese. On Automatic it
  follows OrcaSlicer's language (`es`, `de`, `zh_CN`; `zh_TW` shows Simplified Chinese; anything else shows
  English), and **Settings > Language** lists all five. Shared words follow OrcaSlicer's own translations (cama,
  Platte, 盘, capa, Schicht, 层). German uses "Sie"; Chinese uses full-width punctuation and the system's Chinese font.

### Changed

- Moving a pocket by hand unticks **Centre on the face** for it. Tick it again to send the pocket back to the
  middle of its face.
- The line under the 3D view now also says that a pocket can be dragged.
- Insert names in the pocket list, the plan, the pauses and **Have ready at the printer** are written in the page
  language, the same way as in the insert menu ("Ø6 × 3 mm disc" rather than "6x3 magnet").
- Error messages no longer repeat the plugin's English explanation after the translated sentence. A file path,
  OrcaSlicer's own error text and the name of the object are still shown, and an Apply refused for one pocket says
  which pocket and why. The pause text written into the project ("Embedder: insert 2 x 6x3 magnet") stays in
  English: it is G-code that OrcaSlicer shows as is.
- Number fields follow the page language. In Brazilian Portuguese, Portuguese "mesa" now names the plate.
- In a narrow window, where the form sits above the 3D view, the view no longer jumps when a click or a drag
  changes the pocket panel above it.

### Fixed

- Typing "2.5" into a millimetre field (custom insert size, cover, clearances) on a German, Spanish or Portuguese
  system gave 25, or the field's maximum. A point or a comma is now the decimal sign in every language, typed or
  pasted.

Pockets that an earlier Apply already wrote into the project cannot be moved. Tick one for removal, place it
again and apply.

## [0.3.0] - 2026-11-16

### Changed

- A pocket for a disc (a round magnet, an NFC sticker or coin) is now a hexagon instead of a circle. It is as
  wide across the flats as the round pocket was, so the six flats hold the disc in place, and the six corners
  stay open: air and spare glue get out, and the insert goes all the way down.
- A pocket for a block keeps its size and gets a 1 mm round vent on each of its four corners (smaller on a very
  narrow block), for the same reason. The vents run the whole depth of the pocket.
- The vertical slot behind a side face has the corner vents too. The two next to the wall open along the wall
  only, so the wall keeps the thickness you asked for.
- This applies to open and embedded pockets. Pause and cover heights are the same as before.
- The new pocket panel names the shape and shows two sizes: the fit, and how wide the pocket is with its
  corners or vents. The 3D view draws the pocket as it will be cut.
- The warning for a pocket that reaches outside the part now follows the new outline: a corner of the hexagon
  or a vent that comes through a thin wall is reported.

A pocket added by an older version keeps its round or plain box shape. To change it, tick it for removal, add
it again and apply.

## [0.2.1] - 2026-11-16

### Fixed

- Apply works on projects saved by OrcaSlicer 2.5.1. It stopped with "object not found where expected" on
  them, because OrcaSlicer 2.5.1 records one more detail on each object of a project.
- Apply and removing pockets also work on projects whose XML is written in other valid ways: attributes in
  another order, single quotes, or spaces around `=`. Everything Embedder does not change stays as it was.

## [0.2.0] - 2026-11-15

### Changed

- A new look for the Embedder tab, shared with the other plugins of the family: a teal app bar with the
  Embedder mark, the project's state and name, and Load again; coloured panels with icons; a clearer type
  scale and the Manrope typeface; light and dark themes that follow OrcaSlicer.
- The Embed tab is laid out in three columns when the window is wide: the new pocket on the left, the 3D view
  in the middle, the pockets to add on the right. It drops to two columns, then one, as the window narrows,
  and the 3D view always fills the height it is given.
- The new pocket panel shows the planned pocket (size, cavity, pause and cover) in a highlighted block, with
  Add pocket at its foot. Magnets and NFC tags carry their own colours in the insert list and the pocket list.
- The pocket list says what to have ready at the printer and at which heights the print will pause, with
  Apply and a summary of what it will write at its foot.
- After Apply, the result shows the pause height first, then where the copy was written and Open in
  OrcaSlicer.
- Settings are grouped in panels with an index, and unsaved changes are named in one save bar.
- The no-project screen has a new illustration.

### Fixed

- A long pocket in the list no longer wraps onto a second line that starts with a stray "· Embedded".

## [0.1.1] - 2026-11-15

### Changed

- The Embedder brand artwork: logo, wordmark and lockups, README heroes, feature icons, the how-it-works
  and pocket-types diagrams, install cards, Orca Cloud store images, social images and a release banner.
  The README, Orca Cloud and install images show real screenshots of the Embedder tab.
- New tab icon, UI icons and empty-state images in the Embedder tab. They follow the light and dark theme;
  the cover row of a planned pocket and Save as preset now carry their icons.

## [0.1.0] - 2026-11-14

### Added

- Embedder tab for OrcaSlicer 2.5: load the open project's current plate, view its parts in 3D and
  click a face to place an insert.
- Built-in insert presets: 15 disc magnets, 4 block magnets, 7 round NFC stickers, 2 NFC coins and
  an NFC card. Save your own disc or block sizes as presets.
- Open pockets on any face, cut along the inward face normal.
- Embedded pockets on flat and upright faces, sealed under a cover, with a native OrcaSlicer pause
  on the first layer above the cavity. Pockets that end at the same height share one pause.
- Settings for XY clearance, Z clearance and cover thickness (magnets and NFC), with English and
  Brazilian Portuguese interface languages.
- Blocks for embedded pockets when the print sequence is "by object", the printer profile has no
  pause G-code, a raft or variable layer height is used, instances differ, or the face is tilted.
  Warnings for thin covers, NFC pockets near magnets and existing custom G-code on the pause layer.
- Apply writes a new project copy with the pockets as negative parts and opens it in OrcaSlicer.
  The original project is never changed. Earlier Embedder pockets and pauses in a project can be
  removed or re-applied.
- Centre on the face: a pocket can go in the middle of the flat face that was clicked.
- The pocket list shows the inserts to have ready (every pocket, open ones too, once per copy).
- Old applied copies are cleaned up: the newest copy of each project and this session's copies are kept,
  older ones beyond 10 or older than 30 days are deleted after Apply, and Settings has a Clear old copies
  button that shows the space it frees.
- The warning about someone else's custom G-code on the pause layer now shows while placing a pocket.

### Fixed

- A project copy without `Metadata/model_settings.config` loads instead of failing with an internal error;
  malformed numbers in the project files report "bad package".
- Very long project names (non-Latin scripts) no longer make the new copy's file name too long on Linux.
- Staged pockets are planned again after a settings change or a deleted preset, so the list and the pauses
  match what Apply writes; a pocket that no longer fits is taken off the list with a notice.
- A language choice that cannot be saved is logged instead of raising into OrcaSlicer.
- Projects without OrcaSlicer's part list (`model_settings.config`) and bare mesh objects are refused, with
  a translated reason, when a pocket is placed instead of failing at Apply with an internal error.
- Every error code the plugin sends has a translation.
