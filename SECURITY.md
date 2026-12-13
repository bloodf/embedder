# Security

Embedder does not use the network and has no cloud service. It runs inside OrcaSlicer, reads a copy of
the project that OrcaSlicer exports, and writes new project files.

## What it touches

- **Project copy:** the file OrcaSlicer exports into the plugin's storage folder
  (`<storage>/jobs/<id>/source.3mf`). Embedder parses it in memory. Nothing is extracted to disk, and the
  zip is read with the standard library only.
- **Applied copies:** new `.3mf` files written in the plugin's storage folder, through a temporary file,
  never over an existing file. The project you opened is never written.
- **Settings:** `settings.json` in the storage folder, with your clearances, cover thickness, language
  and own insert presets. Values are checked against fixed ranges when they are read and written.
- **Opening a copy:** after Apply, the plugin asks the operating system to open the applied file in
  OrcaSlicer (`open -a` on macOS, the OrcaSlicer executable on Linux and Windows). It only opens a `.3mf`
  that sits directly in the storage folder, and refuses any other path from the page.
- **Threads:** the plugin asks OrcaSlicer for permission to run background threads, so parsing and writing
  do not block the interface.
- **Starting a program:** **Open in OrcaSlicer** starts the launcher above. OrcaSlicer asks once whether
  Embedder may start a program; No is fine, the page then shows where the copy is to open by hand.

## What the Orca Cloud scanner flags, and why

The listing's security summary is worked out from the code. These are the items it names and what they do:

- **Other plugins' access:** `mesh.py`, shared by the bloodf plugins, puts a small entry for Embedder in an
  in-memory registry that the other plugins of the set read, so they know it is there. Nothing is written to
  disk or sent anywhere, and Embedder only logs a request it gets from another plugin.
- **Control processes:** before deleting an old applied copy, Embedder checks whether the OrcaSlicer window that
  wrote or opened it still runs: `os.kill(pid, 0)` on macOS and Linux (signal 0 sends nothing, it only asks
  whether the process exists) and, on Windows, `OpenProcess` and `GetExitCodeProcess` through `ctypes` on
  `kernel32`. The answer only decides whether a copy may be deleted; an unsure answer keeps it.
- **Run programs:** the Open in OrcaSlicer launch above.
- **Native code:** the `ctypes` call above, Windows only.
- **Dynamic code, environment variables, OrcaSlicer profiles:** the page is one built HTML file; on Linux the
  launcher reads `APPIMAGE`; the plugin reads six values of the active profile (see the README).

## Your project file

Embedder reads whatever 3MF OrcaSlicer exports. A project can be large, so loading one takes time and
memory; meshes go to the page in 256 KiB chunks. Embedder checks sizes, indexes and numbers it takes from
the page, and refuses a pocket whose point is not on the clicked face.

Applied copies contain your whole project, including any model you did not mean to share. Treat them like
the original. When you report a bug, you can attach a project, but remove anything private first.

## What to check on the printer

A pause that holds a magnet in place is a physical process. Magnets can jump to a steel nozzle or move the
print head. Put each insert in the right way up and look at the print before you resume. Embedder does not
move the printer and does not send commands to it; the pause is OrcaSlicer's own layer pause, which runs
your printer profile's pause G-code.

## Reporting a vulnerability

Please don't open a public issue. Use GitHub's private
[security advisory](https://github.com/bloodf/embedder/security/advisories/new) form and include
the version, what an attacker can do, and how to reproduce it. You'll get an answer within a week.
