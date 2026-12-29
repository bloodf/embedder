# Contributing

Thanks for helping. Bug reports, projects that fail to load and pull requests are all welcome. Releases
are listed on the [releases page](../../releases) and on Orca Cloud.

## Reporting a problem

Open an issue with:

- the Embedder version (Settings page of the Embedder tab) and the OrcaSlicer version and OS
- the project (`.3mf`) if you can share it, or a small project that shows the same problem
- what you did, what you expected and what happened
- the plugin log: `<OrcaSlicer data folder>/log/python_*.log`

Remove anything private from a project before you attach it.

## Set up

Use Python 3.12 or newer and Node.js 26. The plugin uses only the Python standard library.
The build reads licence files from the installed UI dependencies.

```sh
git clone https://github.com/bloodf/embedder
cd embedder
(cd ui && npm ci --ignore-scripts)
python3 -m pip install -r requirements-dev.txt  # in a virtual environment
python3 scripts/build.py                        # writes dist/embedder_any.whl
python3 -m unittest discover -s tests
```

Page tests need Node and Chrome or Chromium (`CHROME=...`). Run headless Chrome with
`--use-mock-keychain --password-store=basic`. The scenarios of the 3D view (selecting and dragging a pocket)
drive real mouse events in a second Chrome with software WebGL; the others run without WebGL.

To try a build in OrcaSlicer: **File > Plugins > Install local plugin**, pick
`dist/embedder_any.whl`, then **Activate**. Python errors and `print()` output go to
`<OrcaSlicer data folder>/log/python_*.log`.

## Layout

```text
src/embedder/          plugin sources
src/embedder/ui/       the built tab page and the tab icon
scripts/build.py       builds the single-file plugin
tests/                 unit tests, a fake `orca` module and 3MF fixtures built in the tests
ui/                    the Vue 3 + Tailwind CSS project for the tab, with the three.js viewer
assets/                README, store and social images
docs/                  reference documentation
```

## Rules for code

- **Standard library only** in the plugin. No dependencies.
- **Only `plugin.py` imports `orca`.** Keep everything else testable without OrcaSlicer.
- **Never write the user's project.** Embedder writes new copies in its own storage folder.
- **Python is the single source of geometry.** The page draws what Python returns.
- **3MF facts come from a source.** Check a format detail against OrcaSlicer's source or a real project
  before using it, and list it in `docs/3mf.md`. The plugin is GPL-3.0-only: do not copy code from
  projects with an incompatible licence.
- Keep functions small and files focused. Comment only what isn't obvious from the code.

## Tests

Write the test first. Every change needs a test that fails without it. `tests/fake_orca.py` has a fake
`orca` module, and the 3MF fixtures are built inside the tests. The page is a Vue 3 + Tailwind CSS project in
`ui/`: change it there, then `cd ui && npm ci --ignore-scripts && npm run build && npm test`. Run the
whole suite before you open a pull request.

If you change what a pocket or a pause looks like in the file, slice an applied copy with the OrcaSlicer
command line or the GUI and check the pocket and the pause in the G-code.

## Commits and pull requests

- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/):
  `feat(pocket): ...`, `fix(threemf): ...`, `docs: ...`, `test: ...`.
- One topic per pull request. Describe what changed, how you tested it, and whether you tried it in
  OrcaSlicer 2.5.
- Add a line under `## [Unreleased]` in `CHANGELOG.md`.

## Assets

Images live in `assets/` and the tab icon in `src/embedder/ui/icon.png` (the store tile at 40x40 RGBA, its dark surround transparent). There are two sets.

**The marketing art** is what the README, the Orca Cloud listing and the GitHub social preview show: the store tile,
the main, square and four feature images, the social preview and the README heroes, in English (the feature and
README images also in Brazilian Portuguese, for README.pt-BR.md). The artwork in `assets/marketing/source/` carries the family icon and an empty screenshot panel.
`scripts/marketing.py` copies the 512x512 tile unchanged and fits the other images to their listing size (1600x900 main,
feature and hero images, 900x900 square, 1280x640 social preview), finds the panel from the pixels, pastes a real
render of the page inside it, and records every export (source, operation, size, bytes, date) under `exports` in
`assets/asset-manifest.json`. It also scales the README's plain screenshots (`assets/readme/embedder-screen-*`):

```sh
node ui/tests/page/shots.mjs                                      # dist/shots/*.png: the built page and the real plugin
uv run --no-project --with pillow python scripts/marketing.py     # the exports, and their records in the manifest
```

Look at every export at full size before committing: no text of the art may be cut by a crop, and the screenshot must
be readable.

**The brand kit** is the rest: the identity marks, diagrams, install cards, the other social formats and the release
banner, made from [docs/brand-images-prompt.md](docs/brand-images-prompt.md); each image has an SVG master and a PNG.
The icons inside the page come from the shared Orca UI foundation (`@orca-plugins/ui-foundation/src/icons.ts`), and the no-project
illustration (`ui/src/assets/embedder-insert.webp`) is the foundation's Embedder illustration; neither is drawn
here. The app bar in `ui/src/App.vue` embeds the same 40x40 PNG as the tab.

Screenshots inside images are real renders of the built page, never drawn or edited by hand. The kit's SVG masters
keep their 16:10 screenshot frames empty; the PNGs get the renders:

```sh
node ui/tests/page/shots.mjs                                   # dist/shots/*.png: the built page and the real plugin
uv run --no-project --with pillow python scripts/frames.py     # places them at the frames in assets/asset-manifest.json
```

`frames.py` also makes the social and install PNGs opaque on the background the manifest records for each
(`#181c22` or `#f5f6f8`), since they are posted or shown where the page colour is unknown. Run on its own output
it gives the same bytes. Identity marks, feature tiles and UI icons stay transparent; where one is shown in the
README, use a `<picture>` with its light and dark variant.

`shots.mjs` drives headless Chrome (with `--use-mock-keychain --password-store=basic` and software WebGL)
against `ui/tests/page/shots_host.py`, which runs `plugin.py` under the test double of `orca` on a project
built in code, so every number on a screenshot is the plugin's own answer. The artwork scripts and the marketing icon test
use Pillow from `requirements-dev.txt`. Orca Cloud images must stay under 2 MB (`marketing.py` checks).

The fonts used in the artwork (Manrope and IBM Plex Mono, SIL Open Font License) live in `assets/fonts/`
next to their licence texts; the plugin does not ship them.

## License

By contributing you agree that your work is released under the [GPL-3.0-only](LICENSE) license.

## Privacy

Keep the owner's private setup out of source, tests, fixtures, docs, commits,
branch names, issues, pull requests and comments. Do not include machine names,
home or worktree paths, private network details, service ports or hostnames,
thread and task IDs, personal email or provider accounts, quota or credit data,
device identifiers, Wi-Fi names, or secrets.

Use RFC 5737 addresses such as `192.0.2.10`, example domains, `printer-1`,
`<serial>`, and `$HOME/...`. Keep hardware findings and redact the identifying
details. Run `sh scripts/check-privacy.sh` before submitting changes.
