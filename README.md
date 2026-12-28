<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/readme/embedder-hero-dark-en.png">
    <img alt="Embedder: magnet and NFC pockets, with the pause at the right layer" src="assets/readme/embedder-hero-light-en.png" width="100%">
  </picture>
</p>

<h1 align="center">🧲 Embedder</h1>
<p align="center"><b>Magnet and NFC pockets, with the pause at the right layer.</b><br><sub>An OrcaSlicer plugin · by bloodf</sub></p>

<p align="center">
  <a href="https://cloud.orcaslicer.com/p/58222d4f9e52"><img alt="Install from Orca Cloud" src="https://img.shields.io/badge/Orca_Cloud-Install-00675b?style=for-the-badge"></a>
  <a href="https://github.com/bloodf/embedder/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/bloodf/embedder?style=for-the-badge&color=00675b"></a>
  <img alt="OrcaSlicer 2.5+" src="https://img.shields.io/badge/OrcaSlicer-2.5%2B-555?style=for-the-badge">
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/github/license/bloodf/embedder?style=for-the-badge&color=555"></a>
</p>

<p align="center">
  <a href="#-install">Install</a> · <a href="#-features">Features</a> · <a href="#-how-to-use">How to use</a> · <a href="#-faq">FAQ</a> · <a href="README.pt-BR.md">Português</a>
</p>

## ✨ What it does

Embedder puts magnets, NFC stickers and nuts inside your 3D prints. You pick an insert size and click the face of the part where it goes, and Embedder cuts a pocket with the right clearance. For a pocket that is sealed inside the print, it also adds a pause at the layer where the cavity is about to close, so you can drop the insert in before the printer covers it. It works on a copy of your project, and the original is never changed.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/readme/embedder-screen-pockets-dark-en.png">
    <img alt="The Embedder tab: the new pocket form on the left, a fridge tile in the 3D view with two magnet pockets, and on the right the list of pockets, the inserts to have ready and the height where the print will pause" src="assets/readme/embedder-screen-pockets-light-en.png" width="100%">
  </picture>
</p>

## 📦 Install

First find OrcaSlicer's **Plugins** window:

- **Windows and Linux:** click the small ▾ arrow right of **File** at the top-left corner of the OrcaSlicer window, then **Plugins**. (**Plugins** is not inside **File** here.)
- **macOS:** click **File** in the menu bar at the top of the screen, then **Plugins**.

From Orca Cloud: subscribe to [Embedder on Orca Cloud](https://cloud.orcaslicer.com/p/58222d4f9e52), then open **Plugins**, click **Refresh** and tick **Activate**.

From a file:

1. Download `embedder_any.whl` from the [latest release](https://github.com/bloodf/embedder/releases/latest).
2. Open **Plugins** as above, click the small arrow on the left end of the **Install plugin** button and choose **Install local plugin**, then click it and pick the wheel.
3. Tick **Activate** and allow the background thread when OrcaSlicer asks. The first time you press **Open in OrcaSlicer**, OrcaSlicer asks once more whether Embedder may start a program: that is the button opening the copy. No is fine; then open the file with **File > Open Project**.
4. Open the **Embedder** tab, next to Prepare, Preview and Device.

Embedder is an independent project, not made or supported by the OrcaSlicer team. Credits for the code and fonts it builds on are in [NOTICE.md](NOTICE.md).

| Requirement | Detail |
|---|---|
| OrcaSlicer | 2.5.0 or newer |
| Printer profile | A pause G-code (`machine_pause_gcode`) for embedded pockets. Most profiles have one. Open pockets need none. |
| Python packages | None |
| Network | None |

## 🧰 Features

<table>
  <tr>
    <td width="50%" valign="top">
      <img alt="Place pockets where they belong: the Embedder tab with one magnet pocket added and a second one placed on the top face of a fridge tile" src="assets/orca-cloud/embedder-feature-01-placement-en.png" width="100%">
      <p><b>Click where it goes</b><br>Rotate the part in the 3D view and click a face. The pocket shows there before anything is written.</p>
    </td>
    <td width="50%" valign="top">
      <img alt="Fit magnets into your prints: the insert list open on the disc magnet sizes, with a hexagonal pocket for a 10 x 3 mm magnet in the 3D view" src="assets/orca-cloud/embedder-feature-02-magnets-en.png" width="100%">
      <p><b>Magnet sizes built in</b><br>15 disc magnets from 3x1 to 20x3 mm and 4 block magnets, with clearance you can tune for your printer.</p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img alt="Make room for NFC stickers: a round badge with a hexagonal pocket for a 25 mm NFC sticker under a 0.6 mm cover" src="assets/orca-cloud/embedder-feature-03-nfc-en.png" width="100%">
      <p><b>NFC stickers too</b><br>7 round stickers from 10 to 38 mm, 2 coin tags and a card, under a 0.6 mm cover by default.</p>
    </td>
    <td width="50%" valign="top">
      <img alt="Pause at the right layer: the list of two magnet pockets, the inserts to have ready at the printer and the pause at Z 7.20 mm" src="assets/orca-cloud/embedder-feature-04-pause-en.png" width="100%">
      <p><b>Pause at the right layer</b><br>OrcaSlicer's own layer pause, on the first layer above the cavity. You see it on the layer slider.</p>
    </td>
  </tr>
</table>

| | Feature | What you get |
|---|---|---|
| | Embedded pockets | The print seals a cavity under a cover on a flat face or behind an upright wall. The default cover is 1.0 mm for magnets and 0.6 mm for NFC. Check the pause on the first layer above the cavity. |
| | Open pockets | A pocket cut into any face, tilted ones included, for press-fit after printing. No pause. |
| | Vented shapes | A disc sits in a hexagon and a block in a box with a 1 mm round vent on each corner. Air and spare glue get out, so the insert goes all the way down. |
| | Pick the shape | Circle, hexagon, square or rectangle, each the smallest that holds the insert. Your pick is kept for its preset. |
| | Side-face slots | Behind an upright wall the insert stands on edge in a vertical slot and is dropped in from above. |
| | Fridge magnets on the bottom | Choose a magnet, its polarity and a pocket type. **Auto**, **1**, **2** or **4** places pockets on the base with room for corners, vents and walls. **All objects** tries each object once and reports any it skips. Check the staged count before applying. |
| | Polarity mark | Mark a magnet pocket "N up" or "S up". The mark shows in the pocket list and on the result card after Apply, so each magnet goes in the right way round. OrcaSlicer and the printer do not show it at the pause: keep the list at hand. |
| | Centre on the face | Puts the pocket in the middle of the flat face you click, which is what a lid, a base or a tile needs. |
| | Your own sizes | Any disc, block or nut, saved by name and kept between sessions. A nut of shape Disc is a hex nut, measured across its flats; other pocket shapes clear its corners. |
| | Inserts to have ready | The list counts each printed copy, including existing inserts you keep and open pockets. Check each pause separately. |
| | Shared pauses | Pockets that end at the same height share one pause. |
| | Warnings while you place | A thin cover, a pocket that reaches outside the part, an NFC tag within 10 mm of a magnet, or your own custom G-code already on the pause layer. |
| | Safe copy | **Apply** writes a new project. Press **Open in OrcaSlicer** to open that copy. Your original stays unchanged. |
| | Remove or re-apply | Pockets and pauses Embedder made are marked. Load the project again and they are listed, ready to remove. |
| | Tidy storage | Embedder checks older copies before cleanup. Files it cannot verify stay in the plugin folder for manual review. |

Built-in sizes, in mm:

| Insert | Sizes |
|---|---|
| Disc magnets, diameter x thickness | 3x1, 4x2, 5x1, 5x2, 5x3, 6x2, 6x3, 8x2, 8x3, 10x2, 10x3, 10x5, 12x3, 15x3, 20x3 |
| Block magnets, length x width x thickness | 10x5x2, 10x5x3, 20x10x2, 20x10x5 |
| Round NFC stickers, diameter (0.4 mm deep) | 10, 13, 20, 22, 25, 30, 38 |
| NFC coins | 25x1, 30x2 |
| NFC card | 85.6 x 54 x 0.9 |
| Hex nuts, across flats x thickness (hexagon pocket) | M3 5.5x2.4, M4 7x3.2, M5 8x4, M6 10x5 |
| Square nuts, side x thickness | M3 5.5x2.4, M4 7x3.2, M5 8x4 |

The full rules for pocket shapes, the pause, warnings and limits are in [docs/pockets.md](docs/pockets.md).

<a id="-how-to-use"></a>
## 🛠️ How to use

1. Open your project in OrcaSlicer and pick the plate with the part.
2. Open the **Embedder** tab and press **Load project**.
3. Under **Insert**, choose a size from the list, or pick **Custom size…** at its end and enter your own. Under **Pocket type**, choose **Embedded** or **Open**.
4. Click a face or press Enter in the 3D view for the keyboard controls. Choose the part and face, then use **Offsets** for a point measured from the part’s centre. **Dimensions** shows the position and fit.
5. Press **Add pocket**. Add more the same way.
6. Press **Apply** to save a new copy, then **Open in OrcaSlicer**. If opening fails or you decline the launch, use **File > Open Project** and the path on the result card. Use **File > Save Project As** to keep the copy outside plugin storage.
7. Check that the new copy is open. Slice it and verify each expected pause on the layer slider. Resolve any missing pause before printing.
8. Start the print. When it pauses, put the insert in and resume.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/readme/embedder-screen-applied-dark-en.png">
    <img alt="After Apply: New copy written, 2 pockets added, a pause at Z 7.20 mm, the path of the copy in the plugin folder and the Open in OrcaSlicer button" src="assets/readme/embedder-screen-applied-light-en.png" width="720">
  </picture>
</p>

To edit a pocket, select its row under **Pockets to add**. Drag it, choose **Move here** under **Place without the 3D view**, or focus the 3D view and use the arrow keys to step 0.5 mm (5 mm with Shift). R turns the pocket 15°. Embedded wall slots follow the wall and cannot be turned. Delete removes the selected pocket. To move one saved in an earlier copy, mark it for removal and place it again.

Each load can produce one copy. If Apply times out, retry the same request to recover the result. If a size or fit changed in another window, review the updated previews and press **Apply** again. To make further changes, open the new copy and press **Load project**.

## 🔒 Privacy and safety

| | What and where |
|---|---|
| Reads | The copy of the current plate that OrcaSlicer exports into the plugin's storage folder, and six values of the active profile: layer height, first layer height, pause G-code, print sequence, raft layers and printable area. |
| Writes | New `.3mf` copies and `settings.json`, both in its own storage folder. Never the project you opened. |
| Sends | Nothing. Embedder does not use the network and has no cloud service or telemetry. |
| Printer | No commands. The pause is OrcaSlicer's own layer pause, which runs your profile's pause G-code. Embedder never picks M600 or any other command itself. |

An applied copy contains your whole project, so treat it like the original. A magnet can snap to a steel nozzle or the print head: put it in with the right side up and look before you resume. More in [SECURITY.md](SECURITY.md).

## ❓ FAQ

<details>
<summary>Where is the project I saved with Apply?</summary>

OrcaSlicer 2.5 plugins work on an exported copy of the current plate. **Apply** saves the pockets and pauses to a new file in the plugin folder. Press **Open in OrcaSlicer**. If it cannot start, the result card shows the path to use with **File > Open Project**. Check the file name before slicing.
</details>

<details>
<summary>Embedded is off for my plate. Why?</summary>

Embedder shows the reason. Embedded pockets are blocked when the print sequence is "By object" (OrcaSlicer ignores layer pauses then), the printer profile has no pause G-code, the object prints on a raft (an object's own Raft layers of 0 lifts a project raft), the object has a variable or per-range layer height, copies of the object sit on another plate, or the face is tilted. They are also refused when the pocket would reach below the bed, would have no printed layer under it, or the pause would come before the second layer. Open pockets still work.
</details>

<details>
<summary>The print did not pause.</summary>

Check that the print sequence is “By layer” and that the printer profile has pause G-code. If you changed layer height, load the new project again. When the schedule changes, **Refresh pauses** saves an updated copy. Open that copy and check the slider. Embedder keeps existing layer commands and warns when one takes the place of a pause.
</details>

<details>
<summary>Why is the pocket a hexagon?</summary>

A hexagon is as wide across the flats as a round pocket would be, so the six flats hold the disc and the six corners stay open for air and spare glue. A block gets a box with a 1 mm round vent on each corner for the same reason. The tab shows both sizes: the fit, and how wide the pocket is with its corners or vents. A pocket added by a version before 0.3.0 keeps its shape until you remove it and add it again. Want a round hole, a square or a rectangle instead? Pick it under **Pocket shape**.
</details>

<details>
<summary>Can I change the pockets after Apply?</summary>

Yes, on the new copy. Open it, press **Load project** again, and Embedder lists the pockets and pauses it made (their names start with "Embedder"), so you can tick them for removal and add new ones. Pockets and pauses you made by hand are left alone.
</details>

<details>
<summary>My object has several copies. Does each one get a pocket?</summary>

Yes. A negative part cuts every copy of that object. The insert list counts the printable instances on the plate. Copies must have the same orientation and scale apart from a Z rotation and a move.
</details>

<details>
<summary>Apply stopped with "object not found where expected".</summary>

That was a bug with projects saved by OrcaSlicer 2.5.1, fixed in Embedder 0.2.1. Update the plugin.
</details>

<details>
<summary>Embedder says my project has no part list.</summary>

Cut objects with connectors, bare mesh objects without a parts list, and hand-made 3MF files without OrcaSlicer's part list (`model_settings.config`) are not supported. Embedder says so when you click, before anything is written. Saving the project from OrcaSlicer once adds the part list.
</details>

<details>
<summary>Where do the copies go, and do they pile up?</summary>

Embedder keeps the newest copy of each project, copies in use and files whose original write time or contents it cannot verify. This includes copies made by older versions without a content checksum. After Apply, it cleans up eligible copies older than 30 days or beyond the ten most recent eligible copies. In **Settings > Old project copies**, review the protected filenames separately. **Clear old copies** only removes files that were eligible when you confirmed and are still unchanged and unused. Use **File > Save Project As** to keep your own copy.
</details>

<details>
<summary>OrcaSlicer asks whether Embedder may start a program.</summary>

That is **Open in OrcaSlicer**: it asks the system to open the new copy in OrcaSlicer. OrcaSlicer asks once and remembers a Yes. If you say No, Embedder says so and shows where the copy is; open it with **File > Open Project**.
</details>

<details>
<summary>On Linux, Open in OrcaSlicer starts a second window.</summary>

On Linux the button starts the OrcaSlicer executable (or the AppImage) with the file, which may open a second window instead of reusing the running one. Close the old window, or open the file from **File > Open Project**.
</details>

<details>
<summary>My NFC tag does not read.</summary>

A magnet close to a tag can stop it from reading. Embedder warns when an NFC pocket is within 10 mm of a magnet pocket. A cover thinner than two layers also gets a warning, because the insert may show through.
</details>

## 🌍 Languages

English, Brazilian Portuguese, Spanish, German, Simplified Chinese, Polish and Russian. Embedder follows OrcaSlicer's language, or the one you pick under **Settings > General**.

## 🧩 More plugins by bloodf

| | Plugin | What it does | |
|:-:|---|---|---|
| <img src="https://raw.githubusercontent.com/bloodf/orca_organizer/main/assets/orca-cloud/orca_organizer-tile.png" alt="Organizer icon" width="40"> | 🧩 [Organizer](https://github.com/bloodf/orca_organizer) | Arrange parts by their real outline and fill a plate with more copies. | [Install](https://cloud.orcaslicer.com/p/5bf381fd42d4) |
| <img src="assets/orca-cloud/embedder-tile.png" alt="Embedder icon" width="40"> | 🧲 **Embedder** · you are here | Magnet and NFC pockets, with the pause at the right layer. | |
| <img src="https://raw.githubusercontent.com/bloodf/orca_print_calculator/main/assets/orca-cloud/orca_print_calculator-tile.png" alt="Print Calculator icon" width="40"> | 💰 [Print Calculator](https://github.com/bloodf/orca_print_calculator) | Price every plate: filament, energy, labour, fees and margin. | [Install](https://cloud.orcaslicer.com/p/521c07cf6de2) |
| <img src="https://raw.githubusercontent.com/bloodf/spooler/main/assets/orca-cloud/spooler-tile.png" alt="Spooler icon" width="40"> | 🧵 [Spooler](https://github.com/bloodf/spooler) | Your Spoolman stock inside OrcaSlicer, with what is left on each spool. | [Install](https://cloud.orcaslicer.com/p/50c35dcbd6f3) |
| <img src="https://raw.githubusercontent.com/bloodf/kobracontrol/main/assets/orca-cloud/kobracontrol-tile.png" alt="Kobra Control icon" width="40"> | 🟣 [Kobra Control](https://github.com/bloodf/kobracontrol) | Run the Anycubic Kobra X from OrcaSlicer over your LAN. | [Install](https://cloud.orcaslicer.com/p/59c786285255) |
| <img src="https://raw.githubusercontent.com/bloodf/u1control/main/assets/orca-cloud/u1control-tile.png" alt="U1 Control icon" width="40"> | 🔵 [U1 Control](https://github.com/bloodf/u1control) | Run the Snapmaker U1 from OrcaSlicer: toolheads, camera, files. | [Install](https://cloud.orcaslicer.com/p/55b8c347d443) |
| <img src="https://raw.githubusercontent.com/bloodf/flashforgecontrol/main/assets/orca-cloud/flashforgecontrol-tile.png" alt="Flashforge Control icon" width="40"> | 🟠 [Flashforge Control](https://github.com/bloodf/flashforgecontrol) | Monitor Flashforge prints, temperatures and filament slots over LAN. | [Source](https://github.com/bloodf/flashforgecontrol/tree/main) |
| <img src="https://raw.githubusercontent.com/bloodf/crealitycontrol/main/assets/orca-cloud/crealitycontrol-tile.png" alt="Creality Control icon" width="40"> | 🟢 [Creality Control](https://github.com/bloodf/crealitycontrol) | Follow Creality prints and check CFS slots on supported firmware. | [Source](https://github.com/bloodf/crealitycontrol/tree/main) |

Each plugin works independently. Flashforge Control and Creality Control are available as source code.

## 🤝 Contributing

Bug reports, projects that fail to load and pull requests are welcome: start with [CONTRIBUTING.md](CONTRIBUTING.md) and open an [issue](https://github.com/bloodf/embedder/issues). The developer material is in [docs/](docs): [pockets, pauses and limits](docs/pockets.md), [architecture](docs/architecture.md), [3MF notes](docs/3mf.md), [releasing](docs/release.md) and the [Orca Cloud description](docs/orca-cloud-description.md). See also the [changelog](CHANGELOG.md), the [code of conduct](CODE_OF_CONDUCT.md) and [SECURITY.md](SECURITY.md).

## 📄 License

GPL-3.0-only. See [LICENSE](LICENSE).

When distributing code, preserve the required notices. Mark and date changes and provide corresponding source when required. This also applies to AI-assisted adaptations. For independent work inspired by the project, I appreciate the optional credit “Inspired by [Embedder](https://github.com/bloodf/embedder) by bloodf”. See [AGENTS.md](AGENTS.md).

<p align="center"><sub>by bloodf</sub></p>
