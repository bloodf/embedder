"""Owner decisions of 2026-12-13 on the review: fridge magnets only (EMB-008), a copy saved over in place is kept
(EMB-013), a custom nut disc is a hex nut across flats (EMB-014)."""

import math
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_session  # noqa: E402

import fixtures  # noqa: E402
import pocket  # noqa: E402
import presets  # noqa: E402
import session  # noqa: E402


class FridgeMagnetsOnly(test_session.Base):
    def test_a_non_magnet_insert_is_refused(self):
        r = self.load(fixtures.build, objects=[fixtures.cube_object("a", size=60)])
        for which in ({"preset": "nut-hex-m3"}, {"preset": "nfc-sticker-25"}, {"preset": "nfc-card"},
                      {"custom": {"kind": "nut", "shape": "disc", "d": 6, "t": 3}}):
            for obj in (0, "all"):
                self.assertEqual(self.error(self.s.auto_fridge, {"job": r["job"], "object": obj, "count": "auto", **which}),
                                 "not_magnet", which)
        self.assertTrue(self.s.auto_fridge({"job": r["job"], "object": 0, "count": "auto", "preset": "magnet-disc-6x2"})["count"])


class SavedOverCopies(test_session.Base):
    apply, pocket = test_session.Apply.apply, test_session.Apply.pocket
    def test_a_copy_saved_over_after_apply_is_never_deleted(self):
        r = self.load()
        first = self.apply(r["job"], [self.pocket()])
        r = self.load()
        self.apply(r["job"], [self.pocket()])
        with open(first["path"] + session.OWNER_SUFFIX, "w", encoding="utf-8") as f:   # its window has ended
            f.write(fixtures.owner_note(first["path"], test_session.Apply.ended_pid()))
        fresh = session.Session(self.storage, self.store.effective)
        self.assertEqual(fresh.copies_status()["count"], 1, "untouched: it may go")
        t = time.time() + 5
        os.utime(first["path"], (t, t))   # OrcaSlicer's Save wrote over it
        self.assertEqual(fresh.copies_status()["count"], 0)
        self.assertNotIn("confirmation", fresh.copies_status())
        self.assertTrue(os.path.exists(first["path"]))

    def test_the_owner_note_records_the_written_time(self):
        out = self.apply(self.load()["job"], [self.pocket()])
        with open(out["path"] + session.OWNER_SUFFIX, encoding="utf-8") as f:
            pid, mtime, digest = f.read().split()
        self.assertEqual(digest, fixtures.owner_note(out["path"], os.getpid()).split()[-1])
        self.assertEqual((int(pid), int(mtime)), (os.getpid(), os.stat(out["path"]).st_mtime_ns))

    def test_an_edit_at_publication_does_not_become_the_recorded_content(self):
        publish = session.threemf._publish

        def edited(tmp, out):
            publish(tmp, out)
            with open(out, "r+b") as f:
                f.write(b"edit")

        with mock.patch.object(session.threemf, "_publish", edited):
            first = self.apply(self.load()["job"], [self.pocket()])
        self.apply(self.load()["job"], [self.pocket()])
        path = first["path"]
        with open(path + session.OWNER_SUFFIX, encoding="ascii") as f:
            pid, stamp, digest = f.read().split()
        self.assertNotEqual(digest, fixtures.owner_note(path, int(pid)).split()[-1])
        with open(path + session.OWNER_SUFFIX, "w", encoding="ascii") as f:
            f.write("%d %s %s" % (test_session.Apply.ended_pid(), stamp, digest))
        fresh = session.Session(self.storage, self.store.effective)
        self.assertIn(os.path.basename(path), fresh.copies_status()["review"])
        self.assertTrue(os.path.isfile(path))

    def test_an_old_note_with_only_a_pid_still_reads(self):
        out = self.apply(self.load()["job"], [self.pocket()])
        with open(out["path"] + session.OWNER_SUFFIX, "w", encoding="utf-8") as f:
            f.write("4242")
        self.assertEqual(session._owner(out["path"]), 4242)


class CustomNuts(unittest.TestCase):
    def test_a_custom_nut_disc_is_measured_across_flats(self):
        corners = 7.0 * 2 / math.sqrt(3) + 0.4
        for insert in (presets.resolve({"custom": {"kind": "nut", "shape": "disc", "d": 7, "t": 3}}, []),
                       presets.parse_user({"name": "my nut", "kind": "nut", "shape": "disc", "d": 7, "t": 3})):
            self.assertAlmostEqual(pocket.fit(insert, "hexagon", 0.2)[0], 7.4)
            for shape in ("circle", "square", "rectangle", "slot"):
                self.assertAlmostEqual(pocket.fit(insert, shape, 0.2)[0], corners, msg=shape)
        magnet = presets.resolve({"custom": {"kind": "magnet", "shape": "disc", "d": 7, "t": 3}}, [])
        self.assertAlmostEqual(pocket.fit(magnet, "circle", 0.2)[0], 7.4)


if __name__ == "__main__":
    unittest.main()
