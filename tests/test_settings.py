import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "src", "embedder")]
import settings  # noqa: E402


class StoreTests(unittest.TestCase):
    def test_a_save_waits_out_a_windows_reader_and_a_failed_backup_keeps_it(self):
        """Windows refuses os.replace while another window reads settings.json: retried. The .bak copy failing after
        settings.json was written still counts as saved."""
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "settings.json")
            real, calls = os.replace, []

            def flaky(src, dst):
                calls.append(dst)
                if len(calls) == 1:
                    raise PermissionError(5, "in use")
                if dst.endswith(".bak"):
                    raise PermissionError(5, "in use")
                return real(src, dst)
            st = settings.Store(path)
            with mock.patch.object(settings.os, "replace", flaky), mock.patch.object(settings, "REPLACE_TRIES", 2):
                st.update({"xy_clearance": 0.15})
            self.assertEqual(settings.Store(path).effective()["xy_clearance"], 0.15)
            self.assertEqual(st.effective()["xy_clearance"], 0.15)

    def test_defaults_without_storage(self):
        s = settings.Store().effective()
        self.assertEqual(s, settings.DEFAULTS)
        self.assertEqual((s["xy_clearance"], s["z_clearance"], s["cover_magnet"], s["cover_nfc"]), (0.2, 0.2, 1.0, 0.6))
        self.assertEqual(s["ui_language"], "auto")
        self.assertEqual(s["user_presets"], [])

    def test_update_validates_and_ignores_unknown(self):
        st = settings.Store()
        out = st.update({"xy_clearance": 0.3, "z_clearance": "0.1", "cover_magnet": 2, "cover_nfc": float("nan"),
                         "nope": 1, "ui_language": "klingon"})
        self.assertEqual(out["xy_clearance"], 0.3)
        self.assertEqual(out["z_clearance"], 0.2)      # wrong type ignored
        self.assertEqual(out["cover_magnet"], 2.0)     # whole numbers are fine
        self.assertIsInstance(out["cover_magnet"], float)
        self.assertEqual(out["cover_nfc"], 0.6)        # not finite
        self.assertNotIn("nope", out)
        self.assertEqual(out["ui_language"], "auto")
        self.assertEqual(st.update({"ui_language": "pt-BR"})["ui_language"], "pt-BR")
        for lang in ("es", "de", "zh-CN", "pl", "ru", "en", "auto"):
            self.assertEqual(st.update({"ui_language": lang})["ui_language"], lang)

    def test_ranges_and_booleans(self):
        st = settings.Store()
        out = st.update({"xy_clearance": -0.1, "z_clearance": 5, "cover_magnet": True, "cover_nfc": 11})
        self.assertEqual((out["xy_clearance"], out["z_clearance"], out["cover_magnet"], out["cover_nfc"]), (0.2, 0.2, 1.0, 0.6))
        self.assertEqual(st.update({"xy_clearance": 0})["xy_clearance"], 0.0)

    def test_file_roundtrip_atomic_and_corrupt_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "settings.json")
            settings.Store(path).update({"xy_clearance": 0.15})
            self.assertEqual(settings.Store(path).effective()["xy_clearance"], 0.15)
            self.assertEqual(sorted(os.listdir(d)), ["settings.json", "settings.json.bak", "settings.json.lck"])   # no temporary file left; the lock file stays
            with open(path, "w") as f:
                f.write("{broken")
            self.assertEqual(settings.Store(path).effective()["xy_clearance"], 0.15)   # from the backup, not dropped

    def test_callables(self):
        box = []
        st = settings.Store(load=lambda: box[-1] if box else "", save=box.append)
        st.update({"cover_nfc": 0.8})
        self.assertEqual(json.loads(box[-1])["cover_nfc"], 0.8)
        self.assertEqual(settings.Store(load=lambda: box[-1], save=box.append).effective()["cover_nfc"], 0.8)

    def test_effective_is_a_copy_and_unchanged_update_does_not_write(self):
        box = []
        st = settings.Store(load=lambda: "", save=box.append)
        st.effective()["xy_clearance"] = 9
        self.assertEqual(st.effective()["xy_clearance"], 0.2)
        st.update({"xy_clearance": 0.3})
        st.update({"xy_clearance": 0.3, "bogus": 1})
        self.assertEqual(len(box), 1)

    def test_user_presets_are_validated(self):
        st = settings.Store()
        good = {"id": "user-1", "name": "Mine", "kind": "magnet", "shape": "disc", "d": 7, "t": 2}
        out = st.update({"user_presets": [good, {"name": ""}]})
        self.assertEqual([p["id"] for p in out["user_presets"]], ["user-1"])
        self.assertEqual(st.update({"user_presets": "x"})["user_presets"], out["user_presets"])

    def test_pocket_shapes_are_kept_per_preset_and_validated(self):
        st = settings.Store()
        self.assertEqual(st.effective()["pocket_shapes"], {})
        st.effective()["pocket_shapes"]["x"] = "circle"                      # a copy, not the defaults
        self.assertEqual(settings.DEFAULTS["pocket_shapes"], {})
        out = st.update({"pocket_shapes": {"magnet-disc-6x3": "circle", "user-1": "square", "nfc-card": "oval",
                                           "": "circle", "x" * 41: "circle"}})
        self.assertEqual(out["pocket_shapes"], {"magnet-disc-6x3": "circle", "user-1": "square"})
        self.assertEqual(st.update({"pocket_shapes": ["circle"]})["pocket_shapes"], out["pocket_shapes"])
        many = {"user-%d" % i: "hexagon" for i in range(settings.MAX_POCKET_SHAPES + 5)}
        kept = st.update({"pocket_shapes": many})["pocket_shapes"]
        self.assertEqual(list(kept), list(many)[-settings.MAX_POCKET_SHAPES:], "the newest, last, are kept")

    def test_pocket_shapes_keep_their_order_in_the_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "settings.json")
            settings.Store(path).update({"pocket_shapes": {"user-b": "circle", "user-a": "square"}})
            self.assertEqual(list(settings.Store(path).effective()["pocket_shapes"]), ["user-b", "user-a"])

    def test_a_huge_whole_number_in_the_file_is_ignored_not_a_crash(self):
        """A hand-edited settings.json with a 400-digit number: float() overflows, so math.isfinite raised and every
        command failed until the file was deleted. Out of range: ignored like any other bad value."""
        huge = "1" + "0" * 400
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "settings.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write('{"xy_clearance": %s, "user_presets": [{"id": "user-a", "name": "A", "kind": "magnet", '
                        '"shape": "disc", "d": %s, "t": 2}]}' % (huge, huge))
            out = settings.Store(path).effective()
        self.assertEqual(out["xy_clearance"], 0.2)
        self.assertEqual(out["user_presets"], [])


if __name__ == "__main__":
    unittest.main()
