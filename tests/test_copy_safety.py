"""Cleanup only touches the verified, unchanged copies seen in the confirmation."""
import os
import time
from pathlib import Path
from unittest.mock import patch

import test_session
import session


class CopySafety(test_session.Base):
    def copy(self, n, days=40):
        p = Path(self.storage, "My Part-embedder-20250101-0000%02d-abcdef.3mf" % n)
        p.write_bytes(b"test")
        stamp = time.time() - days * 86400 + n
        os.utime(p, (stamp, stamp))
        Path(str(p) + ".owner").write_text(test_session.fixtures.owner_note(p, os.getppid()))
        return p

    def test_clear_and_prune_leave_unverified_edits_for_manual_review(self):
        self.copy(12)
        older = []
        for n, note in enumerate((None, b"4242", b"0 12", b"\xff", b"bad", b"9" * 5000)):
            p = self.copy(n)
            older.append(p)
            record = Path(str(p) + ".owner")
            if note is None:
                record.unlink()
            else:
                record.write_bytes(note)
        with patch.object(session, "pid_alive", return_value=False):
            self.assertEqual(self.s._prune(), 0)
            status = self.s.copies_status()
            self.assertEqual(status["count"], 0)
            self.assertCountEqual(status["review"], [p.name for p in older])
            self.assertTrue(all(p.exists() for p in older))

    def test_new_sibling_is_not_in_the_confirmation(self):
        a, b = self.copy(1), self.copy(2)
        status = self.s.copies_status()
        self.assertEqual(status["count"], 1)
        self.copy(3)
        token = status["confirmation"]
        self.assertEqual(self.s.clear_copies(token)["removed"], 1)
        self.assertFalse(a.exists())
        self.assertTrue(b.exists())
        for wrong in (None, token):
            self.assertEqual(self.error(self.s.clear_copies, wrong), "bad_request")
            self.assertTrue(b.exists())

    def test_new_version_with_the_same_size_and_timestamp_is_skipped(self):
        a, _ = self.copy(1), self.copy(2)
        status = self.s.copies_status()
        stamp = a.stat().st_mtime_ns
        replacement = a.with_suffix(".new")
        replacement.write_bytes(b"edit")
        os.utime(replacement, ns=(stamp, stamp))
        replacement.replace(a)
        self.assertEqual(self.s.clear_copies(status["confirmation"])["removed"], 0)
        self.assertEqual(a.read_bytes(), b"edit")

    def test_restored_timestamp_before_the_first_listing_does_not_authorize_cleanup(self):
        if os.name != "posix":
            self.skipTest("POSIX ctime records changes to the file")
        edited, untouched, newest = (self.copy(n) for n in (1, 2, 3))
        stamp = edited.stat().st_mtime_ns
        # Date the writer's note to the original save so even a coarse clock distinguishes today's edit.
        os.utime(str(edited) + session.OWNER_SUFFIX, ns=(stamp, stamp))
        edited.write_bytes(b"edit")
        os.utime(edited, ns=(stamp, stamp))
        self.assertEqual(self.s._prune(), 1)
        self.assertEqual(edited.read_bytes(), b"edit")
        self.assertEqual(self.s.copies_status()["review"], [edited.name])
        self.assertFalse(untouched.exists())
        self.assertTrue(newest.exists())

    def test_legacy_time_alone_cannot_prove_the_bytes_are_unchanged(self):
        older, _ = self.copy(1), self.copy(2)
        Path(str(older) + session.OWNER_SUFFIX).write_text("%d %d" % (os.getppid(), older.stat().st_mtime_ns))
        self.assertEqual(self.s._prune(), 0)
        self.assertIn(older.name, self.s.copies_status()["review"])
        self.assertTrue(older.is_file())

    def test_a_replacement_with_the_same_metadata_is_never_cleaned_up(self):
        for i, action in enumerate(("clear", "prune")):
            with self.subTest(action=action):
                edited, clean, _ = (self.copy(i * 3 + n) for n in (1, 2, 3))
                stamp = edited.stat().st_mtime_ns
                edited.write_bytes(b"edit")
                os.utime(edited, ns=(stamp, stamp))
                # Filesystem change time is not a reliable edit indicator on every platform.
                later = time.time_ns() + 10**9
                os.utime(str(edited) + session.OWNER_SUFFIX, ns=(later, later))
                if action == "clear":
                    status = self.s.copies_status()
                    self.assertIn(edited.name, status["review"])
                    self.s.clear_copies(status["confirmation"])
                else:
                    self.s._prune()
                self.assertEqual(edited.read_bytes(), b"edit")
                self.assertFalse(clean.exists())

    def test_recheck_after_listing_for_clear_and_prune(self):
        real_delete = self.s._delete
        for n, prune in enumerate((False, True)):
            with self.subTest(prune=prune):
                edited, leased, _ = (self.copy(i + 3 * n) for i in (1, 2, 3))
                token = self.s.copies_status()["confirmation"]

                def race(copies):
                    edited.write_bytes(b"user saved a project")
                    Path(session._lease(str(leased))).touch()
                    return real_delete(copies)

                with patch.object(self.s, "_delete", race):
                    if prune:
                        self.s._prune()
                    else:
                        self.s.clear_copies(token)
                self.assertTrue(edited.exists() and leased.exists())

    def test_listing_sweeps_only_aged_temporary_writes(self):
        copy = self.copy(1)
        aged, fresh, other = (Path("%s.%s.tmp" % (copy, h)) for h in ("0123abcd", "89abcdef", "notahex1"))
        for p in (aged, fresh, other):
            p.write_bytes(b"partial")
        stamp = time.time() - (session.STALE_JOB_DAYS + 1) * 86400
        for p in (aged, other):
            os.utime(p, (stamp, stamp))
        self.s.copies_status()
        self.assertFalse(aged.exists())
        self.assertTrue(fresh.exists() and other.exists() and copy.exists())
