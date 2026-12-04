"""Two OrcaSlicer windows (or processes) share one storage folder: settings, job folders and the tab icon must not
step on each other. Each Store / Session here stands for one window."""

import builtins
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "src", "embedder"), os.path.join(ROOT, "tests")]
import fixtures  # noqa: E402
import session  # noqa: E402
import settings  # noqa: E402

PRESET = {"name": "Mine", "kind": "magnet", "shape": "disc", "d": 7, "t": 2}


class Tmp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.path = os.path.join(self.dir, "settings.json")


class SharedSettings(Tmp):
    def test_one_window_does_not_overwrite_the_other_windows_settings(self):
        a, b = settings.Store(self.path), settings.Store(self.path)
        a.update({"xy_clearance": 0.3})
        b.update({"z_clearance": 0.4})
        got = settings.Store(self.path).effective()
        self.assertEqual((got["xy_clearance"], got["z_clearance"]), (0.3, 0.4))

    def test_a_window_sees_what_the_other_saved(self):
        a, b = settings.Store(self.path), settings.Store(self.path)
        a.update({"user_presets": [{**PRESET, "id": "user-a"}]})
        self.assertEqual([p["id"] for p in b.effective()["user_presets"]], ["user-a"])
        b.update({"user_presets": b.effective()["user_presets"] + [{**PRESET, "id": "user-b"}]})
        self.assertEqual([p["id"] for p in a.effective()["user_presets"]], ["user-a", "user-b"])

    def test_the_temporary_file_is_not_shared_between_writers(self):
        """Another writer's temporary file in the way (here a folder by the old fixed name) does not stop a save."""
        os.mkdir(self.path + ".tmp")
        self.assertEqual(settings.Store(self.path).update({"xy_clearance": 0.3})["xy_clearance"], 0.3)
        names = set()
        real = builtins.open

        def spy(file, *a, **kw):
            names.add(os.path.basename(str(file)))
            return real(file, *a, **kw)
        with mock.patch("builtins.open", spy):
            st = settings.Store(self.path)
            t = threading.Thread(target=st.update, args=({"z_clearance": 0.1},))
            t.start()
            t.join()
            st.update({"z_clearance": 0.3})
        tmps = {n for n in names if n.endswith(".tmp")}
        self.assertTrue(all(str(os.getpid()) in n for n in tmps), tmps)
        self.assertGreaterEqual(len(tmps), 2, "each thread writes its own temporary file")
        self.assertNotIn("settings.json.tmp", tmps)

    def test_threads_saving_at_once_lose_nothing(self):
        stores = [settings.Store(self.path) for _ in range(4)]
        keys = ["xy_clearance", "z_clearance", "cover_magnet", "cover_nfc"]
        threads = [threading.Thread(target=s.update, args=({k: 0.5},)) for s, k in zip(stores, keys)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        got = settings.Store(self.path).effective()
        self.assertEqual([got[k] for k in keys], [0.5] * 4)

    def test_a_save_waits_for_the_other_windows_lock(self):
        os.mkdir(self.path + ".lock")
        threading.Timer(0.2, os.rmdir, (self.path + ".lock",)).start()
        start = time.monotonic()
        settings.Store(self.path).update({"xy_clearance": 0.3})
        self.assertGreaterEqual(time.monotonic() - start, 0.15)
        self.assertFalse(os.path.exists(self.path + ".lock"), "released")

    def test_a_lock_left_by_a_crashed_window_is_taken_over(self):
        os.mkdir(self.path + ".lock")
        old = time.time() - 3600
        os.utime(self.path + ".lock", (old, old))
        self.assertEqual(settings.Store(self.path).update({"xy_clearance": 0.3})["xy_clearance"], 0.3)

    def test_a_lock_that_is_never_released_does_not_block_saving_forever(self):
        os.mkdir(self.path + ".lock")
        with mock.patch.object(settings, "LOCK_WAIT", 0.1):
            self.assertEqual(settings.Store(self.path).update({"xy_clearance": 0.3})["xy_clearance"], 0.3)
        self.assertTrue(os.path.isdir(self.path + ".lock"), "someone else's lock is left alone")


class SharedPocketShapes(Tmp):
    def test_a_shape_picked_in_one_window_survives_a_pick_in_the_other(self):
        a, b = settings.Store(self.path), settings.Store(self.path)
        a.update({"pocket_shapes": {"magnet-disc-6x3": "square"}})
        b.update({"pocket_shapes": {"nfc-sticker-25": "circle"}})
        self.assertEqual(settings.Store(self.path).effective()["pocket_shapes"],
                         {"magnet-disc-6x3": "square", "nfc-sticker-25": "circle"})

    def test_a_pick_goes_last_and_none_forgets_one(self):
        st = settings.Store(self.path)
        st.update({"pocket_shapes": {"a": "square", "b": "circle"}})
        self.assertEqual(list(st.update({"pocket_shapes": {"a": "hexagon"}})["pocket_shapes"].items()), [("b", "circle"), ("a", "hexagon")])
        self.assertEqual(st.update({"pocket_shapes": {"b": None}})["pocket_shapes"], {"a": "hexagon"})
        self.assertEqual(st.update({"pocket_shapes": {"zz": "nope"}})["pocket_shapes"], {"a": "hexagon"})   # a bad pick changes nothing


class CorruptSettings(Tmp):
    def test_a_corrupt_file_falls_back_to_the_backup(self):
        settings.Store(self.path).update({"xy_clearance": 0.3, "user_presets": [{**PRESET, "id": "user-a"}]})
        with open(self.path, "w", encoding="utf-8") as f:
            f.write('{"xy_clearance": 0.')   # cut short
        st = settings.Store(self.path)
        self.assertEqual(st.effective()["xy_clearance"], 0.3)
        st.update({"z_clearance": 0.1})   # the next save keeps the saved values
        got = settings.Store(self.path).effective()
        self.assertEqual((got["xy_clearance"], got["z_clearance"], len(got["user_presets"])), (0.3, 0.1, 1))

    def test_a_file_that_is_not_an_object_or_not_text_falls_back_too(self):
        settings.Store(self.path).update({"xy_clearance": 0.3})
        for junk in (b"[1, 2]", b"\xff\xfe\x00junk"):
            with open(self.path, "wb") as f:
                f.write(junk)
            self.assertEqual(settings.Store(self.path).effective()["xy_clearance"], 0.3)

    def test_no_backup_and_a_corrupt_file_reads_as_defaults(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("not json")
        self.assertEqual(settings.Store(self.path).effective(), settings.DEFAULTS)

    def test_a_deleted_file_is_a_reset_not_a_restore(self):
        settings.Store(self.path).update({"xy_clearance": 0.3})
        os.remove(self.path)
        self.assertEqual(settings.Store(self.path).effective()["xy_clearance"], 0.2)


class SettingsEdges(Tmp):
    def test_both_the_file_and_its_backup_garbled_read_as_defaults(self):
        for p in (self.path, self.path + ".bak"):
            with open(p, "w", encoding="utf-8") as f:
                f.write("{")
        self.assertEqual(settings.Store(self.path).effective(), settings.DEFAULTS)

    def test_a_folder_where_no_lock_can_be_made_still_saves(self):
        with mock.patch("os.mkdir", side_effect=PermissionError("read-only")):
            self.assertEqual(settings.Store(self.path).update({"xy_clearance": 0.3})["xy_clearance"], 0.3)

    def test_a_lock_released_while_it_is_checked_is_taken(self):
        os.mkdir(self.path + ".lock")
        real = os.stat

        def stat(p, *a, **kw):
            if str(p).endswith(".lock"):
                os.rmdir(p)   # the other window lets go right now
                raise FileNotFoundError(p)
            return real(p, *a, **kw)
        with mock.patch("os.stat", stat):
            self.assertEqual(settings.Store(self.path).update({"xy_clearance": 0.3})["xy_clearance"], 0.3)

    def test_raw_is_what_the_file_holds_now(self):
        a, b = settings.Store(self.path), settings.Store(self.path)
        a.update({"xy_clearance": 0.3})
        self.assertEqual(b.raw(), {"xy_clearance": 0.3})


class SharedJobs(Tmp):
    def load(self, s):
        job_id, source = s.new_job()
        fixtures.cube(source)
        return s.load(job_id, "p.3mf", 1, {})

    def test_a_load_in_one_window_keeps_the_other_windows_project(self):
        store = settings.Store()
        a, b = session.Session(self.dir, store.effective), session.Session(self.dir, store.effective)
        ra = self.load(a)
        self.load(b)
        time.sleep(0.2)   # deletions run on a worker thread
        self.assertTrue(os.path.isdir(os.path.join(self.dir, "jobs", ra["job"])))
        plan = a.plan({"job": ra["job"], "object": 0, "part": 0, "tri": 2, "point": [110, 110, 20],
                       "preset": "magnet-disc-6x3", "mode": "embedded"})
        self.assertIsNone(plan["blocked"])
        self.assertTrue(a.apply({"job": ra["job"], "pockets": [], "remove": []})["path"].endswith(".3mf"))

    def test_job_folders_left_long_ago_are_still_cleaned(self):
        old = os.path.join(self.dir, "jobs", "abandoned")
        os.makedirs(old)
        past = time.time() - session.STALE_JOB_DAYS * 86400 - 60
        os.utime(old, (past, past))
        s = session.Session(self.dir, settings.Store().effective)
        self.load(s)
        for _ in range(200):
            if not os.path.exists(old):
                break
            time.sleep(0.01)
        self.assertFalse(os.path.exists(old))


if __name__ == "__main__":
    unittest.main()

class SharedCopies(Tmp):
    def apply(self, s):
        job_id, source = s.new_job()
        fixtures.cube(source)
        r = s.load(job_id, "/p/Part.3mf", 1, {})
        return s.apply({"job": r["job"], "pockets": [], "remove": []})["path"]

    def test_another_windows_copies_are_left_for_a_week(self):
        store = settings.Store()
        a, b = session.Session(self.dir, store.effective), session.Session(self.dir, store.effective)
        a1, a2 = self.apply(a), self.apply(a)
        self.apply(b)
        self.assertTrue(os.path.exists(a1) and os.path.exists(a2), "the other window may have them open")
        self.assertEqual(b.copies_status()["count"], 0)
        self.assertEqual(b.clear_copies()["removed"], 0)
        past = time.time() - session.STALE_JOB_DAYS * 86400 - 60
        os.utime(a1, (past, past))
        self.assertEqual(b.copies_status()["count"], 1)
        self.assertEqual(b.clear_copies()["removed"], 1)
        self.assertFalse(os.path.exists(a1))
        self.assertTrue(os.path.exists(a2))


if __name__ == "__main__":
    unittest.main()
