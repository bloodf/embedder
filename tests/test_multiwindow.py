"""Two OrcaSlicer windows (or processes) share one storage folder: settings, job folders and the tab icon must not
step on each other. Each Store / Session here stands for one window."""

import builtins
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "src", "embedder"), os.path.join(ROOT, "tests")]
import fixtures  # noqa: E402
import session  # noqa: E402

OPEN = fixtures.OPEN_POCKET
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



HOLD = """
import sys, time
sys.path.insert(0, sys.argv[1])
import settings
lock = settings.Store(sys.argv[2])._locked()
lock.__enter__()
print("held", flush=True)
time.sleep(60)
"""


class SettingsLock(Tmp):
    """A save never writes without the lock the other windows take. The OS lets go of it when a window's process
    ends, so only a live window that hangs can hold it: then the save fails and says why."""

    def hold(self, store):
        cm = store._locked()
        cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        return cm

    def test_a_save_waits_for_the_other_windows_lock(self):
        cm = self.hold(settings.Store(self.path))
        threading.Timer(0.2, cm.__exit__, (None, None, None)).start()
        start = time.monotonic()
        settings.Store(self.path).update({"xy_clearance": 0.3})
        self.assertGreaterEqual(time.monotonic() - start, 0.15)
        self.assertEqual(settings.Store(self.path).effective()["xy_clearance"], 0.3)

    def test_a_lock_held_past_the_wait_fails_the_save_and_writes_nothing(self):
        settings.Store(self.path).update({"xy_clearance": 0.3})
        with open(self.path, encoding="utf-8") as f:
            before = f.read()
        self.hold(settings.Store(self.path))
        with mock.patch.object(settings, "LOCK_WAIT", 0.1):
            with self.assertRaises(settings.SettingsLocked) as cm:
                settings.Store(self.path).update({"xy_clearance": 0.5})
        self.assertEqual(cm.exception.code, "settings_locked")
        self.assertIn("another OrcaSlicer window", cm.exception.detail)
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(f.read(), before, "nothing written")

    def test_the_lock_of_a_window_that_died_is_free_at_once(self):
        proc = subprocess.Popen([sys.executable, "-c", HOLD, os.path.join(ROOT, "src", "embedder"), self.path],
                                stdout=subprocess.PIPE, text=True)
        self.addCleanup(proc.wait)
        self.assertEqual(proc.stdout.readline().strip(), "held")
        proc.kill()
        proc.wait()
        proc.stdout.close()
        start = time.monotonic()
        self.assertEqual(settings.Store(self.path).update({"xy_clearance": 0.3})["xy_clearance"], 0.3)
        self.assertLess(time.monotonic() - start, 1.0, "no waiting for a lock nobody holds")

    def test_a_folder_where_no_lock_can_be_taken_fails_the_save(self):
        real = builtins.open

        def no_lock(file, *a, **kw):
            if str(file).endswith(settings.LOCK_SUFFIX):
                raise PermissionError(file)
            return real(file, *a, **kw)
        with mock.patch("builtins.open", no_lock), mock.patch.object(settings, "LOCK_WAIT", 0.05):
            with self.assertRaises(settings.SettingsLocked):
                settings.Store(self.path).update({"xy_clearance": 0.3})
        self.assertFalse(os.path.exists(self.path), "nothing written")

    def test_windows_locks_one_byte_and_lets_go(self):
        calls = []

        class Msvcrt:
            LK_NBLCK, LK_UNLCK = 2, 0

            @staticmethod
            def locking(fd, mode, n):
                calls.append((mode, n))
                if len(calls) == 1:
                    raise OSError(36, "busy")   # the first try finds it held
        with mock.patch.object(settings.os, "name", "nt"), mock.patch.object(settings, "msvcrt", Msvcrt, create=True):
            settings.Store(self.path).update({"xy_clearance": 0.3})
        self.assertEqual(calls, [(2, 1), (2, 1), (0, 1)])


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
        self.assertTrue(a.apply({"job": ra["job"], "pockets": [OPEN], "remove": []})["path"].endswith(".3mf"))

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


def dead_pid():
    """The pid of a process that has just ended."""
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    return proc.pid


def owned_by(path, pid):
    with open(path + session.OWNER_SUFFIX, "w", encoding="utf-8") as f:
        f.write("%d %d" % (pid, os.stat(path).st_mtime_ns))


class SharedCopies(Tmp):
    """Each applied copy records the OrcaSlicer process that wrote it (<copy>.owner). A copy whose process has ended
    may go at once; one a live other window wrote may be open there and waits a week."""

    def setUp(self):
        super().setUp()
        store = settings.Store()
        self.a, self.b = session.Session(self.dir, store.effective), session.Session(self.dir, store.effective)

    def apply(self, s):
        job_id, source = s.new_job()
        fixtures.cube(source)
        r = s.load(job_id, "/p/Part.3mf", 1, {})
        return s.apply({"job": r["job"], "pockets": [OPEN], "remove": []})["path"]

    def test_each_copy_records_its_process(self):
        out = self.apply(self.a)
        with open(out + session.OWNER_SUFFIX, encoding="utf-8") as f:
            self.assertEqual(f.read().split()[0], str(os.getpid()))

    def test_a_copy_from_an_ended_session_goes_at_once(self):
        a1, _ = self.apply(self.a), self.apply(self.a)
        self.apply(self.b)
        owned_by(a1, dead_pid())
        self.assertEqual(self.b.copies_status()["count"], 1)
        self.assertEqual(self.b.clear_copies(self.b.copies_status()["confirmation"])["removed"], 1)
        self.assertFalse(os.path.exists(a1) or os.path.exists(a1 + session.OWNER_SUFFIX), "the copy and its owner note")

    def test_a_copy_of_a_live_other_window_waits_a_week(self):
        a1, _ = self.apply(self.a), self.apply(self.a)
        self.apply(self.b)
        owned_by(a1, os.getppid())   # a process that is running and is not this one
        self.assertEqual(self.b.copies_status()["count"], 0)
        past = time.time() - session.STALE_JOB_DAYS * 86400 - 60
        os.utime(a1, (past, past))
        owned_by(a1, os.getppid())
        self.assertEqual(self.b.clear_copies(self.b.copies_status()["confirmation"])["removed"], 1)

    def test_this_processes_copies_stay_as_it_may_have_them_open(self):
        a1, _ = self.apply(self.a), self.apply(self.a)
        self.apply(self.b)   # another Session in this same OrcaSlicer process: a1 says os.getpid()
        self.assertEqual(self.b.copies_status()["count"], 0)

    def test_a_copy_without_a_readable_owner_is_kept(self):
        a1, _ = self.apply(self.a), self.apply(self.a)
        self.apply(self.b)
        for note in (None, "", "x", "0", "-5"):
            if note is None:
                os.remove(a1 + session.OWNER_SUFFIX)
            else:
                with open(a1 + session.OWNER_SUFFIX, "w", encoding="utf-8") as f:
                    f.write(note)
            self.assertEqual(self.b.copies_status()["count"], 0, repr(note))
        past = time.time() - session.STALE_JOB_DAYS * 86400 - 60
        os.utime(a1, (past, past))
        self.assertEqual(self.b.copies_status()["count"], 0)

    def test_an_owner_note_that_cannot_be_written_does_not_fail_the_apply(self):
        stem = os.path.join(self.dir, "x")
        os.mkdir(stem + session.OWNER_SUFFIX)   # a folder in the way
        session._note_owner(stem)
        self.assertIsNone(session._owner(stem))

    def test_a_job_folder_gone_while_checked_is_not_stale(self):
        self.assertFalse(session._stale(os.path.join(self.dir, "missing")))

    def test_an_owner_note_whose_copy_is_gone_is_cleaned(self):
        note = os.path.join(self.dir, "Gone-embedder-20250101-000000-abcdef.3mf" + session.OWNER_SUFFIX)
        with open(note, "w", encoding="utf-8") as f:
            f.write("1")
        self.b.copies_status()
        self.assertFalse(os.path.exists(note))


class ProcessAlive(unittest.TestCase):
    def test_native_current_and_exited_processes(self):
        self.assertTrue(session.pid_alive(os.getpid()))
        self.assertFalse(session.pid_alive(dead_pid()))

    def test_posix(self):
        # Exercise the POSIX branch on every platform without changing the shared os module.
        sentinel_pid = 12345
        for error, expected in ((None, True), (ProcessLookupError(), False),
                                (PermissionError(), True), (OSError("odd"), True)):
            with self.subTest(error=error):
                kill = mock.Mock(side_effect=error)
                with mock.patch.object(session, "os", SimpleNamespace(name="posix", kill=kill)):
                    self.assertEqual(session.pid_alive(sentinel_pid), expected)
                kill.assert_called_once_with(sentinel_pid, 0)

    def test_windows(self):
        class Kernel32:
            def __init__(self, handle, error=0, code=259):
                self.handle, self.error, self.code, self.closed = handle, error, code, False

            def OpenProcess(self, access, inherit, pid):
                return self.handle

            def GetLastError(self):
                return self.error

            def GetExitCodeProcess(self, handle, out):
                out._obj.value = self.code
                return 1

            def CloseHandle(self, handle):
                self.closed = True
        import ctypes
        self.enterContext(mock.patch.object(session, "ctypes", ctypes, create=True))   # imported only on Windows
        alive = lambda k: session._alive_nt(5, k, last_error=k.GetLastError)
        self.assertFalse(alive(Kernel32(0, error=87)))     # no such process
        self.assertTrue(alive(Kernel32(0, error=5)))       # access denied: it exists
        k = Kernel32(42)
        self.assertTrue(alive(k))                          # STILL_ACTIVE
        self.assertTrue(k.closed)
        self.assertFalse(alive(Kernel32(42, code=0)))      # ended, handle still held somewhere
        with mock.patch.object(session, "os", SimpleNamespace(name="nt")), mock.patch.object(session, "_alive_nt", return_value=False) as nt:
            self.assertFalse(session.pid_alive(7))
            nt.assert_called_once_with(7)

    def test_windows_keeps_a_copy_when_the_exit_code_cannot_be_read(self):
        """GetExitCodeProcess failing left the code at 0: "ended", and a live window's copy could be deleted."""
        import ctypes
        self.enterContext(mock.patch.object(session, "ctypes", ctypes, create=True))

        class Failing:
            def OpenProcess(self, access, inherit, pid):
                return 42

            def GetExitCodeProcess(self, handle, out):
                return 0   # failed; out untouched

            def CloseHandle(self, handle):
                self.closed = True
        k = Failing()
        self.assertTrue(session._alive_nt(5, k, last_error=lambda: 0))
        self.assertTrue(k.closed)

    def test_windows_loads_kernel32_with_its_last_error_and_a_pointer_handle(self):
        import ctypes
        made = []

        class Fn:
            def __init__(self, result):
                self.result, self.restype, self.argtypes = result, None, None

            def __call__(self, *a):
                return self.result(*a)

        class Dll:
            def __init__(self, name, use_last_error=False):
                made.append((name, use_last_error))
                self.OpenProcess = Fn(lambda *a: None)
                self.GetExitCodeProcess = Fn(lambda *a: 1)
                self.CloseHandle = Fn(lambda *a: 1)
        self.enterContext(mock.patch.object(session, "ctypes", ctypes, create=True))
        self.enterContext(mock.patch.object(ctypes, "WinDLL", Dll, create=True))
        self.enterContext(mock.patch.object(ctypes, "get_last_error", lambda: 87, create=True))
        self.enterContext(mock.patch.object(session, "_KERNEL32", None, create=True))
        self.assertFalse(session._alive_nt(5))   # OpenProcess failed, and the last error says: no such process
        self.assertEqual(made, [("kernel32", True)])
        k = session._kernel32()
        self.assertIs(k.OpenProcess.restype, ctypes.c_void_p)
        self.assertEqual(made, [("kernel32", True)], "loaded once")


if __name__ == "__main__":
    unittest.main()
