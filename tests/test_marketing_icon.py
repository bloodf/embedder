"""The listing generator must preserve the supplied icon bytes."""
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


class MarketingIconTest(unittest.TestCase):
    def test_listing_tile_preserves_supplied_icon(self):
        spec = importlib.util.spec_from_file_location("marketing", ROOT / "scripts/marketing.py")
        marketing = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(marketing)
        icon = (ROOT / "assets/marketing/source/embedder-workshop-tile.png").read_bytes()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / marketing.SOURCE
            source.mkdir(parents=True)
            (source / "tile.png").write_bytes(icon)
            (root / "assets/orca-cloud").mkdir(parents=True)
            manifest = root / "assets/asset-manifest.json"
            manifest.write_text('{"sources": [], "exports": []}')
            with patch.object(marketing, "ROOT", root), patch.object(marketing, "MANIFEST", manifest), \
                    patch.object(marketing, "EXPORTS", {"assets/orca-cloud/tile.png": ("tile.png", (512, 512), None)}), \
                    patch.object(sys, "argv", ["marketing.py"]), contextlib.redirect_stdout(io.StringIO()):
                marketing.main()
            self.assertEqual((root / "assets/orca-cloud/tile.png").read_bytes(), icon)
            self.assertEqual(json.loads(manifest.read_text())["exports"][0]["bytes"], len(icon))
