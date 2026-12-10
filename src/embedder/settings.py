"""One flat, validated settings store for the Embedder page. Free of the `orca` module."""

import contextlib
import json
import os
import threading
import time

if os.name == "nt":   # imported with the module: a first import inside the plugin's scope writes bytecode (audited)
    import msvcrt
else:
    import fcntl

import pocket
import presets

UI_LANGUAGES = ("auto", "en", "pt-BR", "es", "de", "zh-CN", "pl", "ru")   # "auto": OrcaSlicer's language, then the system's
MAGNET_GRADES = ("N35", "N42", "N52", "ferrite")
FRIDGE_SURFACES = ("steel", "stainless", "board")
DEFAULTS = {
    "ui_language": "auto",
    "xy_clearance": 0.2,     # mm added to the insert's width/diameter on each side
    "z_clearance": 0.2,      # mm added to the insert's thickness
    "cover_magnet": 1.0,     # mm of material sealed over an embedded magnet
    "cover_nfc": 0.6,        # mm of material sealed over an embedded NFC tag
    "magnet_grade": "N35",   # N35 | N42 | N52 | ferrite
    "fridge_surface": "steel",  # steel | stainless | board
    "user_presets": [],      # the user's own insert presets, validated by presets.clean_user_presets
    "pocket_shapes": {},     # preset id -> the pocket shape the user picked for it (pocket.SHAPES), oldest first
}
MAX_POCKET_SHAPES = 500
REPLACE_TRIES = 20   # os.replace retried while a Windows reader (another window, a scanner) holds the file
LOCK_WAIT = 5.0     # s a save waits for another window's lock; then it fails, never writes without it
LOCK_SUFFIX = ".lck"   # the lock file next to settings.json (0.11.14 and older used a ".lock" folder)
RANGES = {"xy_clearance": (0.0, 1.0), "z_clearance": (0.0, 1.0), "cover_magnet": (0.0, 10.0), "cover_nfc": (0.0, 10.0)}


def _clean(key, value):
    """The value to store for key, or None when it is not valid."""
    if key == "ui_language":
        return value if value in UI_LANGUAGES else None
    if key == "magnet_grade":
        return value if value in MAGNET_GRADES else None
    if key == "fridge_surface":
        return value if value in FRIDGE_SURFACES else None
    if key == "user_presets":
        return presets.clean_user_presets(value)
    if key == "pocket_shapes":
        if not isinstance(value, dict):
            return None
        good = [(k, v) for k, v in value.items() if isinstance(k, str) and 0 < len(k) <= 40 and v in pocket.SHAPES]
        return dict(good[-MAX_POCKET_SHAPES:])     # the newest: the page adds a pick last
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    low, high = RANGES[key]   # compared, not converted: NaN, infinity and a whole number too big for a float all fail
    return float(value) if low <= value <= high else None


def _merge_shapes(saved, picks):
    """The saved picks with `picks` laid over them, the new ones last (newest last); a pick of None forgets one. No
    valid pick at all changes nothing."""
    saved = saved if isinstance(saved, dict) else {}
    good = {k: v for k, v in picks.items() if v is None or _clean("pocket_shapes", {k: v})}
    if not good:
        return saved
    return {**{k: v for k, v in saved.items() if k not in good}, **{k: v for k, v in good.items() if v is not None}}


class SettingsLocked(RuntimeError):
    """Another OrcaSlicer window holds the settings lock: nothing was saved. `code` is stable for the page."""
    code = "settings_locked"

    def __init__(self, detail):
        super().__init__(detail)
        self.detail = detail


def _try_lock(f):
    """Take the OS lock on the open lock file without waiting. The OS lets go of it when the process ends."""
    try:
        if os.name == "nt":
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _unlock(f):
    if os.name == "nt":
        with contextlib.suppress(OSError):
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    # POSIX: closing the file lets go of flock


def _parse(text):
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("settings are not an object")
    return data


class Store:
    """JSON file at `path`, or load() -> text / save(text) callables when no path is available. Several OrcaSlicer
    windows may share the file: each save re-reads it under a lock folder and changes only the keys it was given, a
    change saved by another window is read back when the file changed, and a copy in <path>.bak stands in for a
    file that no longer parses."""

    def __init__(self, path=None, load=None, save=None):
        self.path, self._load, self._save = path, load, save
        self.lock = threading.RLock()
        self._seen = None   # (inode, mtime, size) of the file self.data was read from
        self.data = self._read()

    def _stamp(self):
        try:
            st = os.stat(self.path)
        except OSError:
            return None
        return st.st_ino, st.st_mtime_ns, st.st_size

    def _read(self):
        if not self.path:
            try:
                return _parse(self._load()) if self._load else {}
            except (ValueError, TypeError):
                return {}
        self._seen = self._stamp()
        for path in (self.path, self.path + ".bak"):
            try:
                with open(path, encoding="utf-8") as f:
                    return _parse(f.read())
            except FileNotFoundError:
                return {}   # no file: nothing saved (a deleted file is a reset, not a restore)
            except (OSError, ValueError):
                continue    # cut short or garbled: the backup
        return {}

    def _sync(self):
        if self.path and self._stamp() != self._seen:
            self.data = self._read()

    @contextlib.contextmanager
    def _locked(self):
        """Across processes: an OS lock (flock, or msvcrt.locking on Windows) on a file next to the settings. A save
        waits LOCK_WAIT for it and then fails: it never writes without it. A window that ended has let go already,
        so only a live window that hangs can keep it."""
        if not self.path:
            yield
            return
        lock = self.path + LOCK_SUFFIX
        try:
            f = open(lock, "a+b")   # never deleted: removing a lock file while another process waits on it races
        except OSError as e:
            raise SettingsLocked("the settings lock %s can't be opened (%s); nothing was saved" % (lock, e)) from None
        try:
            end = time.monotonic() + LOCK_WAIT
            while not _try_lock(f):
                if time.monotonic() > end:
                    raise SettingsLocked("another OrcaSlicer window has held the settings lock for %g s; nothing was "
                                         "saved (close that window, or the one that hangs, and try again)" % LOCK_WAIT)
                time.sleep(0.02)
            try:
                yield
            finally:
                _unlock(f)
        finally:
            f.close()

    def _replace(self, path, text):
        tmp = "%s.%d-%d.tmp" % (path, os.getpid(), threading.get_ident())   # one per writer
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(text)
            for n in range(REPLACE_TRIES):   # Windows: a reader in another window (or a scanner) holds it a moment
                try:
                    os.replace(tmp, path)
                    break
                except PermissionError:
                    if n == REPLACE_TRIES - 1:   # elsewhere a refusal stays: half a second, then the error
                        raise
                    time.sleep(0.025)
        finally:
            with contextlib.suppress(OSError):
                os.remove(tmp)

    def _write(self, data):
        text = json.dumps(data, indent=1)   # in order: pocket_shapes keeps its newest last
        if self.path:
            self._replace(self.path, text)
            self._seen = self._stamp()
            with contextlib.suppress(OSError):   # the copy only stands in for a file that no longer parses
                self._replace(self.path + ".bak", text)
        elif self._save:
            self._save(text)
        self.data = data

    def effective(self):
        with self.lock:
            self._sync()
            out = {**DEFAULTS, "user_presets": [], "pocket_shapes": {}}
            for key in DEFAULTS:
                if key in self.data:
                    clean = _clean(key, self.data[key])
                    if clean is not None:
                        out[key] = clean
            return out

    def raw(self):
        with self.lock:
            self._sync()
            return dict(self.data)

    def update(self, changes):
        """Validate and persist {key: value}; unknown or invalid keys are ignored. Returns effective()."""
        return self.mutate(lambda current: changes)

    def mutate(self, fn):
        """update(fn(effective())), with the read and the write under one lock, so a change another window saves
        in between is never written over. fn may raise to change nothing. The file lock first: a save waiting on
        another window must not hold up a read of this store (the page's own, on the UI thread)."""
        with self._locked(), self.lock:
            if self.path:
                self.data = self._read()   # what the other windows saved meanwhile stays
            changes = fn(self.effective())
            data = dict(self.data)
            for key, value in (changes if isinstance(changes, dict) else {}).items():
                if key == "pocket_shapes" and isinstance(value, dict):   # merged by key: another window's picks stay
                    value = _merge_shapes(data.get(key), value)
                clean = _clean(key, value) if key in DEFAULTS else None
                if clean is not None:
                    data[key] = clean
            if data != self.data:
                self._write(data)
            return self.effective()
