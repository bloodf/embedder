"""Embedder in the plugin mesh (ui-foundation python/mesh.py): one small entry in the shared in-memory registry, a beat
while the tab is loaded, out again on unload. No file: Embedder has nothing for older plugins to read, and the file
layers would touch folders outside its storage folder (OrcaSlicer denies .install_state.json to plugins)."""

import json
import os
import sys
import threading
import time
import unittest
from unittest import mock

import test_plugin   # installs the fake orca; its Base sets up a page on a storage folder

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
plugin = test_plugin.plugin
VENDORED = os.path.join(ROOT, "src", "embedder", "mesh.py")
FOUNDATION = os.path.join(ROOT, "ui", "node_modules", "@orca-plugins", "ui-foundation")


def registry():
    return sys.modules.get("orca_plugin_mesh")


class MeshEntry(test_plugin.Base):
    def setUp(self):
        super().setUp()
        self.addCleanup(self.page.on_unload)

    def test_loading_the_tab_publishes_a_small_entry(self):
        self.page.on_load()
        entry = registry().entries["embedder"]
        self.assertEqual((entry["mesh"], entry["id"], entry["name"], entry["version"]), (1, "embedder", "Embedder", plugin.VERSION))
        self.assertEqual(entry["page"], {"kind": "tab"})
        self.assertEqual((entry["caps"], entry["printers"], entry["wizard"]), ({}, [], {}))
        self.assertEqual(entry["pid"], os.getpid())
        self.assertLess(len(json.dumps(entry)), 400, "kept small")

    def test_the_mesh_never_writes_or_reads_a_file(self):
        self.page.on_load()
        m = plugin._mesh
        self.assertEqual(m.root, "", "no data folder: no presence.json, no .install_state.json scan")
        self.assertFalse(m._writes, "ready() never called")
        self.assertEqual(m.installed(), {})
        self.assertFalse(m.sync_legacy({}))

    def test_a_second_load_keeps_one_entry_and_one_beat(self):
        self.page.on_load()
        first = plugin._mesh
        self.page.on_load()
        self.assertIs(plugin._mesh, first)
        self.assertEqual(sum(1 for t in threading.enumerate() if t.name == "embedder-mesh"), 1)

    def test_unloading_leaves_the_mesh(self):
        self.page.on_load()
        beat = plugin._mesh._beat
        self.page.on_unload()
        self.assertNotIn("embedder", registry().entries)
        beat.join(2)
        self.assertFalse(beat.is_alive())
        self.assertIsNone(plugin._mesh)
        self.page.on_unload()   # twice: nothing left to do

    def test_the_beat_keeps_the_entry_fresh(self):
        with mock.patch.object(plugin, "MESH_BEAT", 0.05):
            self.page.on_load()
            ts = registry().entries["embedder"]["ts"]
            end = time.time() + 2
            while registry().entries["embedder"]["ts"] == ts and time.time() < end:
                time.sleep(0.02)
        self.assertGreater(registry().entries["embedder"]["ts"], ts)

    def test_a_request_from_another_plugin_is_logged_never_raised(self):
        logged = []
        with mock.patch.object(plugin, "log", logged.append), mock.patch.object(plugin, "MESH_BEAT", 0.05):
            self.page.on_load()
            import mesh as shared
            other = shared.Mesh("spooler", "Spooler", "1")
            other.join()
            self.addCleanup(other.leave)
            self.assertTrue(other.send("embedder", "open_window"))
            end = time.time() + 2
            while not logged and time.time() < end:
                time.sleep(0.02)
        self.assertTrue(any("spooler" in line and "open_window" in line for line in logged), logged)

    def test_a_mesh_that_cannot_join_does_not_stop_the_tab(self):
        logged = []
        with mock.patch.object(plugin, "log", logged.append), \
                mock.patch.object(plugin.mesh.Mesh, "join", side_effect=TypeError("not plain")):
            self.page.on_load()
        self.assertIsNone(plugin._mesh)
        self.assertTrue(any("mesh" in line for line in logged), logged)
        self.assertEqual(self.call("hello")["version"], plugin.VERSION)


class Vendored(unittest.TestCase):
    def test_mesh_py_is_the_foundation_copy(self):
        with open(VENDORED, encoding="utf-8") as a, open(os.path.join(FOUNDATION, "python", "mesh.py"), encoding="utf-8") as b:
            self.assertEqual(a.read(), b.read(), "copy ui/node_modules/@orca-plugins/ui-foundation/python/mesh.py")

    def test_the_built_plugin_names_the_foundation_version(self):
        sys.path[:0] = [os.path.join(ROOT, "scripts")]
        import build
        with open(os.path.join(FOUNDATION, "package.json"), encoding="utf-8") as f:
            version = json.load(f)["version"]
        files = build.wheel_files({"version": "9.9.9"})
        self.assertIn("FOUNDATION = %r" % version, files["embedder/__init__.py"].decode())
        self.assertIn("from . import mesh", files["embedder/__init__.py"].decode())
        self.assertIn("embedder/mesh.py", files)


if __name__ == "__main__":
    unittest.main()
