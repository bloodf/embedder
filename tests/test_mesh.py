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


sys.path[:0] = [os.path.join(ROOT, "scripts")]
import build  # noqa: E402


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class Vendored(unittest.TestCase):
    """src/embedder/mesh.py is the foundation's file, kept readable; the wheel packs it without comments and
    docstrings (build.strip_source), which keeps the wheel under its budget."""

    def test_mesh_py_is_the_foundation_code(self):
        self.assertEqual(build.strip_source(read(VENDORED)), build.strip_source(read(os.path.join(FOUNDATION, "python", "mesh.py"))),
                         "copy ui/node_modules/@orca-plugins/ui-foundation/python/mesh.py")

    def test_the_wheel_packs_mesh_py_stripped(self):
        files = build.wheel_files({"version": "9.9.9"})
        packed = files["embedder/mesh.py"].decode()
        self.assertEqual(packed, build.strip_source(read(VENDORED)))
        self.assertNotIn("#", "".join(line.split('"')[0] for line in packed.splitlines()), "no comments")
        self.assertLess(len(packed), len(read(VENDORED)) * 0.8)

    def test_the_strip_drops_only_comments_and_docstrings(self):
        src = '"""Module."""\n# a comment\nimport os  # trailing\n\n\ndef f(x):\n    """Doc."""\n    return "#not" + x\n\n\n' \
              'class C:\n    """Doc."""\n\n\nclass D:\n    """Only a doc."""\n    x = "keep"\n'
        out = build.strip_source(src)
        self.assertNotIn("Module.", out)
        self.assertNotIn("Doc.", out)
        self.assertNotIn("comment", out)
        self.assertIn("'#not'", out)
        ns = {}
        exec(compile(out, "stripped", "exec"), ns)   # noqa: S102 - the test's own snippet
        self.assertEqual(ns["f"]("y"), "#noty")
        self.assertEqual(ns["D"].x, "keep")
        self.assertTrue(isinstance(ns["C"], type))

    def test_the_stripped_mesh_behaves_the_same(self):
        ns = {"__name__": "stripped_mesh"}
        exec(compile(build.strip_source(read(VENDORED)), "mesh.py", "exec"), ns)   # noqa: S102
        m = ns["Mesh"]("embedder", "Embedder", "1")
        m.join(page={"kind": "tab"})
        self.addCleanup(m.leave)
        self.assertEqual(sys.modules["orca_plugin_mesh"].entries["embedder"]["page"], {"kind": "tab"})
        self.assertEqual(ns["CATALOG"]["embedder"]["name"], "Embedder")

    def test_the_built_plugin_names_the_foundation_version(self):
        with open(os.path.join(FOUNDATION, "package.json"), encoding="utf-8") as f:
            version = json.load(f)["version"]
        files = build.wheel_files({"version": "9.9.9"})
        self.assertIn("FOUNDATION = %r" % version, files["embedder/__init__.py"].decode())
        self.assertIn("from . import mesh", files["embedder/__init__.py"].decode())


if __name__ == "__main__":
    unittest.main()
