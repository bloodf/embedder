"""A source checkout is never taken for OrcaSlicer's data folder.

The owner's checkout root is itself a folder named orca_plugins, like OrcaSlicer's <data dir>/orca_plugins, so a
walk-up from a path in the checkout would take the checkout's parent for the data dir and write <parent>/embedder/...
Embedder derives no data folder at all (its mesh entry is memory only, root ""), and everything it writes stays in
plugin.storage(). This proves both against this checkout, and that a real install layout still resolves."""

import os
import shutil
import tempfile
import unittest

import test_plugin   # installs the fake orca; its Base sets up a page on a temporary storage folder

import mesh   # noqa: E402  the vendored ui-foundation mesh.py

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
plugin = test_plugin.plugin


def checkout_parent():
    """The parent of the nearest orca_plugins folder above this checkout ("" when there is none)."""
    cur = ROOT
    while os.path.dirname(cur) != cur:
        if os.path.basename(cur) == "orca_plugins":
            return os.path.dirname(cur)
        cur = os.path.dirname(cur)
    return ""


def snapshot(parent):
    """The names in `parent` (a leak adds one) and the mtimes of everything under <parent>/embedder (a leak writes
    there). Not the siblings' mtimes: other work in them must not fail this test."""
    if not parent:
        return {}
    seen = {name: None for name in os.listdir(parent)}
    for base, dirs, files in os.walk(os.path.join(parent, "embedder")):
        for name in dirs + files:
            path = os.path.join(base, name)
            seen[path] = os.stat(path).st_mtime_ns
    return seen


class RealInstall(unittest.TestCase):
    def test_a_storage_path_in_a_real_data_dir_resolves_to_it(self):
        with tempfile.TemporaryDirectory() as d:
            data = os.path.join(d, "OrcaSlicer")
            os.makedirs(os.path.join(data, "system"))   # OrcaSlicer makes it at startup, before any plugin loads
            for storage in (["embedder"], ["_subscribed", "u", "embedder", "__whl_extracted__", "embedder"],
                            ["plugin_data", "embedder"], ["plugin_data", "_subscribed", "u", "embedder"]):
                path = os.path.join(data, "orca_plugins", *storage)
                os.makedirs(path)
                self.assertEqual(os.path.realpath(mesh.data_root(path)), os.path.realpath(data))


class CheckoutGuard(test_plugin.Base):
    def setUp(self):
        super().setUp()
        self.addCleanup(self.page.on_unload)

    def flow(self):
        """Load, save settings and a preset, a mesh beat, unload: what used to write presence/peer files elsewhere."""
        self.page.on_load()
        self.call("settings.save", settings={"xy_clearance": 0.3})
        self.call("presets.save", preset={"name": "Big", "kind": "magnet", "shape": "disc", "d": 25, "t": 5})
        plugin._mesh.beat()
        self.page.on_unload()

    def test_the_plugin_derives_no_data_dir_from_the_checkout(self):
        self.page.on_load()
        self.assertTrue(os.path.realpath(plugin._storage()).startswith(os.path.realpath(tempfile.gettempdir())))
        self.assertEqual(plugin._mesh.root, "", "memory-only mesh: no data folder")
        self.assertEqual(plugin._mesh._presence_path("embedder"), "")

    def test_a_plugin_flow_writes_nothing_next_to_the_checkout(self):
        parent = checkout_parent()
        before = snapshot(parent)
        self.flow()
        self.assertEqual(snapshot(parent), before)

    def test_storage_in_a_checkout_named_orca_plugins_writes_only_inside_it(self):
        """The bug's layout, wherever the suite runs: storage below an orca_plugins folder with no system/ beside it."""
        top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, top, True)
        storage = os.path.join(top, "orca_plugins", "plugin_data", "embedder")
        os.makedirs(storage)
        plugin._storage_dir = storage
        self.flow()
        self.assertEqual(os.listdir(top), ["orca_plugins"])
        self.assertEqual(os.listdir(os.path.join(top, "orca_plugins")), ["plugin_data"])
        self.assertEqual(os.listdir(os.path.join(top, "orca_plugins", "plugin_data")), ["embedder"])


if __name__ == "__main__":
    unittest.main()
