#!/usr/bin/env python3
"""Pack the built page as it is served: its one module script deflated and base64-encoded into #embedder-js, run by
scripts/page_loader.js. OrcaSlicer on Windows shows the page through WebView2, which takes at most 2 MiB once
base64-encoded (scripts/build.py PAGE_LIMIT), and the plain page no longer fits. Python's zlib, not Node's: Node
bundles Chromium's zlib, whose output differs from mainline zlib, and the committed page must rebuild byte for byte
(macOS zlib 1.2.12 and Linux zlib 1.3.1 give the same bytes here).
Same approach as Spooler's scripts/embed_ui.py.

    python3 scripts/pack_page.py < ui/dist/index.html > src/embedder/ui/app.html   (ui/scripts/emit.mjs runs it)
    python3 scripts/pack_page.py --unpack < src/embedder/ui/app.html               (the page's code, for checks)
"""

import base64
import re
import sys
import zlib
from pathlib import Path

LOADER = Path(__file__).resolve().parent / "page_loader.js"
MODULE = re.compile(r'<script type="module"[^>]*>(.*?)</script>', re.S)
PACKED = re.compile(r'<script type="text/plain" id="embedder-js">([A-Za-z0-9+/=]*)</script>')


def pack(html):
    found = list(MODULE.finditer(html))
    if len(found) != 1 or html.count("</body>") != 1:
        raise SystemExit("the built page must have one module script and one </body>")
    match = found[0]
    packer = zlib.compressobj(9, zlib.DEFLATED, -15)
    data = base64.b64encode(packer.compress(match.group(1).encode("utf-8")) + packer.flush()).decode("ascii")
    page = html[:match.start()] + '<script type="text/plain" id="embedder-js">%s</script>' % data + html[match.end():]
    loader = LOADER.read_text("utf-8").replace("\r\n", "\n")
    return page.replace("</body>", '<script type="module">\n%s</script>\n</body>' % loader, 1)


def unpack(page):
    """The served page with its packed script inflated in place (tests read the page's code through this)."""
    return PACKED.sub(lambda m: zlib.decompress(base64.b64decode(m.group(1)), -15).decode("utf-8"), page, count=1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    source = sys.stdin.buffer.read().decode("utf-8")
    sys.stdout.write(unpack(source) if sys.argv[1:] == ["--unpack"] else pack(source))
