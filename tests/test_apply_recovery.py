"""A preview belongs to its resolved insert and cut. A write belongs to one loaded job."""
import os
from pathlib import Path
from unittest import mock

import test_session_review
import settings
import threemf


class ApplyRecovery(test_session_review.Review):
    def setUp(self):
        super().setUp()
        path = os.path.join(self.storage, "settings.json")
        self.s.settings_fn = settings.Store(path).effective
        self.other = settings.Store(path)

    def test_changed_fit_must_be_previewed_before_publication(self):
        job = self.load()["job"]
        row = self.pocket()
        first = self.s.plan(dict(row, job=job))
        self.assertEqual(first["pause_z"], 19.2)
        self.other.update({"cover_magnet": 3, "xy_clearance": 1})
        self.assertEqual(self.error(self.apply, job, [row]), "stale_preview")
        fresh = self.s.plan(dict(row, job=job))
        self.assertEqual((fresh["pause_z"], fresh["size"][0]), (17.2, 8))
        self.assertEqual(self.error(self.apply, job, [dict(row, revision=first["revision"])]), "stale_preview")
        self.assertFalse(list(Path(self.storage).glob("*.3mf")))
        self.other.update({"ui_language": "de", "cover_nfc": 2})
        out = self.apply(job, [dict(row, revision=fresh["revision"])])
        self.assertEqual(threemf.read(out["path"]).layers[0].top_z, 17.2)

    def test_saved_size_changed_or_removed_and_auto_rows(self):
        insert = {"id": "user-1", "name": "Mine", "kind": "magnet", "shape": "disc", "d": 7, "t": 2}
        self.other.update({"user_presets": [insert]})
        job = self.load()["job"]
        item = self.s.auto_fridge({"job": job, "object": 0, "count": 1, "preset": insert["id"]})["items"][0]
        row = dict(item["args"], revision=item["plan"]["revision"])
        for changes in ([dict(insert, d=8)], []):
            self.other.update({"user_presets": changes})
            self.assertEqual(self.error(self.apply, job, [row]), "stale_preview")
            self.assertFalse(self.s.written)

    def test_pending_load_and_failed_write_release_their_reservations(self):
        job = self.load()["job"]
        new, path = self.s.new_job()
        self.assertEqual(self.error(self.apply, job, [self.pocket()]), "load_busy")
        Path(path).write_bytes(b"not a package")
        self.assertEqual(self.error(self.s.load, new, "", 1, {}), "bad_package")
        with mock.patch.object(self.s, "_write", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                self.apply(job, [self.pocket()])
        self.assertTrue(Path(self.apply(job, [self.pocket()])["path"]).exists())

    def test_result_survives_housekeeping_failure_and_retry_after_reload(self):
        job = self.load()["job"]
        with mock.patch.object(self.s, "_old_copies", side_effect=OSError("directory unavailable")):
            out = self.apply(job, [self.pocket()])
        self.assertIn("cleanup_failed", out["warnings"])
        self.assertEqual(len(threemf.read(out["path"]).embedder_parts()), 1)
        self.load()
        self.assertEqual(self.apply(job, [self.pocket()]), out)
        self.assertEqual(len(self.s.written), 1)

    def test_result_survives_a_failed_temporary_unlink_after_publication(self):
        job = self.load()["job"]
        remove = os.remove

        def fail_tmp(path):
            if str(path).endswith(".tmp"):
                raise PermissionError("file in use")
            remove(path)

        with mock.patch("os.remove", side_effect=fail_tmp):
            out = self.apply(job, [self.pocket()])
        self.assertIn("cleanup_failed", out["warnings"])
        self.assertEqual(len(threemf.read(out["path"]).embedder_parts()), 1)
        self.assertEqual(self.apply(job, [self.pocket()]), out)
        self.assertEqual(len(list(Path(self.storage).glob("*.3mf"))), 1)

    def test_write_only_cleans_up_the_temporary_file_it_created(self):
        job = self.load()["job"]
        occupied = Path(self.storage, "occupied.tmp")
        occupied.write_bytes(b"other writer")
        with mock.patch.object(threemf, "tmp_name", return_value=str(occupied)):
            with self.assertRaises(FileExistsError):
                self.apply(job, [self.pocket()])
        self.assertEqual(occupied.read_bytes(), b"other writer")
        self.assertTrue(Path(self.apply(job, [self.pocket()])["path"]).exists())

    def test_invalid_old_note_preserves_the_result_and_the_unverified_copy(self):
        old = Path(self.storage, "My Part-embedder-20241101-105050-abcdef.3mf")
        old.write_bytes(b"legacy edit")
        Path(str(old) + ".owner").write_bytes(b"\xff")
        job = self.load()["job"]
        out = self.apply(job, [self.pocket()])
        self.assertEqual(self.apply(job, [self.pocket()]), out)
        self.assertTrue(Path(out["path"]).exists())
        self.assertEqual(old.read_bytes(), b"legacy edit")
