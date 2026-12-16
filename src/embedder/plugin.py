"""OrcaSlicer glue: the Embedder tab. The only module that imports `orca`. The page bridge runs on OrcaSlicer's
UI thread; parsing and writing project copies run on the plugin's own threads (session.py)."""

import json
import os
import pkgutil
import queue
import subprocess
import sys
import threading
from pathlib import Path

import orca

import mesh
import presets
import session
import settings

VERSION = "0.0.0-dev"
FOUNDATION = "0.0.0-dev"   # the ui-foundation version, filled in by scripts/build.py
MESH_BEAT = 5.0            # s between beats: a mesh entry without one reads as not answering after 60 s

_store = None
_store_lock = threading.Lock()
_storage_dir = None
_session = None
_session_lock = threading.Lock()
_mesh = None
_mesh_lock = threading.Lock()


def log(msg):
    line = "[embedder] " + str(msg)
    try:
        print(line)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "ascii"
        print(line.encode(enc, "replace").decode(enc))


def json_for_html(data):
    """JSON safe inside a <script> block: no literal <, > or & can end it or open a tag."""
    return json.dumps(data).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


# ---------------------------------------------------------------------- storage, settings, assets

def _storage():
    """The plugin's storage folder ("" when unknown). OrcaSlicer 2.5 answers plugin.storage() only inside a
    plugin callback, so the first answer is kept for the worker threads."""
    global _storage_dir
    if _storage_dir:
        return _storage_dir
    try:
        _storage_dir = orca.host.plugin.storage() or None
    except Exception as e:
        log("no storage folder (%s)" % e)
    return _storage_dir or ""


def _storage_or_raise():
    folder = _storage()
    if not folder:
        raise RuntimeError("no storage folder")
    return folder


def get_store(cap=None):
    """The shared settings store: a file in the storage folder, else the capability's own config."""
    global _store
    with _store_lock:
        if _store is None:
            try:
                _store = settings.Store(os.path.join(_storage_or_raise(), "settings.json"))
            except Exception as e:
                log("settings: no storage folder (%s); using the plugin config" % e)
                if cap is None:
                    return settings.Store()
                _store = settings.Store(load=lambda: json.dumps(_cap_config(cap).get("embedder_settings") or {}),
                                        save=lambda text: cap.save_config(
                                            json.dumps({**_cap_config(cap), "embedder_settings": json.loads(text)})))
        return _store


def _cap_config(cap):
    try:
        data = json.loads(cap.get_config())
    except (ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


if __package__:   # the built wheel
    # Imported with the package, not on first use: OrcaSlicer imports the package outside the plugin's audit scope,
    # but a module first imported later (from get_icon) writes its bytecode cache inside it, and that write is an
    # audited "open" on a descriptor, with no path, shown to the user as a permission prompt without a target.
    from . import _assets  # noqa: E402


def _asset(name):
    """Packaged: the icon from _assets, the page from app.html next to the modules (pkgutil reads it from a folder
    or a zip alike). During development: from src/embedder/ui."""
    if __package__:
        if name == "icon.png":
            return _assets.ICON_PNG
        data = pkgutil.get_data(__package__, name)
        if data is None:
            raise FileNotFoundError("%s is missing from the embedder package" % name)
        return data.decode("utf-8")
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui", name)
    if name.endswith(".png"):
        with open(path, "rb") as f:
            return f.read()
    with open(path, encoding="utf-8") as f:
        return f.read()


def _host_language():
    """OrcaSlicer's UI language: app_info()["language"] (2.5; app_language was removed before 2.5.0, #16324), then the
    old attribute for a build that still has it. None when neither answers."""
    for read in (lambda: (orca.host.app_info() or {}).get("language"), lambda: orca.host.app_language):
        try:
            lang = read()
            lang = lang() if callable(lang) else lang
        except Exception:
            continue
        if isinstance(lang, str) and lang:
            return lang
    return None


def page_html(language="auto"):
    boot = {"version": VERSION, "lang": _host_language(),
            "pref": language if language in settings.UI_LANGUAGES else "auto"}
    return _asset("app.html").replace("__BOOT__", json_for_html(boot), 1)


# ---------------------------------------------------------------------- host reads (UI thread only)

def _call(obj, name):
    attr = getattr(obj, name)
    return attr() if callable(attr) else attr


def _current_plate():
    """1-based plate selected in Orca; plate 1 when the host does not say."""
    try:
        return int(_call(orca.host.model(), "current_plate_index")) + 1
    except Exception:
        return 1


def _live_values():
    """The live preset values a project without its own settings falls back to."""
    out = {}
    try:
        bundle = orca.host.preset_bundle()
    except Exception as e:
        log("no preset bundle (%s)" % e)
        return out
    for key in session.LIVE_KEYS:
        try:
            value = bundle.full_config_value(key)
        except Exception:
            continue
        if value is not None:
            out[key] = value
    return out


def open_in_orca(path):
    """Ask the running OrcaSlicer to open `path` (port of orca_organizer's _open_in_orca). False: no launcher."""
    if sys.platform == "darwin":
        app = next((p for p in Path(sys.prefix).resolve().parents if p.suffix == ".app"), None)
        cmd = ["open", "-a", str(app) if app else "OrcaSlicer", str(path)]
    elif sys.platform.startswith("linux"):
        exe = os.environ.get("APPIMAGE") or os.path.realpath("/proc/self/exe")
        cmd = [exe, str(path)]
    else:
        candidates = [Path(sys.executable)] + [Path(sys.prefix).parent / n for n in ("orca-slicer.exe", "OrcaSlicer.exe")]
        exe = next((c for c in candidates if c.is_file() and "orca" in c.name.lower()), None)
        if exe is None:
            return False
        cmd = [str(exe), str(path)]
    subprocess.Popen(cmd)
    return True


_open_in_orca = open_in_orca


# ---------------------------------------------------------------------- plugin mesh

def _mesh_request(request):
    """A companion's request, on the beat thread. Embedder is a tab, which OrcaSlicer 2.5.3 can't bring forward, and
    has nothing to refresh or set up: logged only."""
    log("mesh: %s asked for %s, which the Embedder tab can't do" % (request.get("from"), request.get("action")))


def _join_mesh():
    """Publish Embedder in the shared registry (memory only). No data folder: no presence file for older plugins (none
    reads one for Embedder) and no scan of .install_state.json (OrcaSlicer denies those files to plugins)."""
    global _mesh
    with _mesh_lock:
        if _mesh is not None:
            return
        m = mesh.Mesh("embedder", "Embedder", VERSION, foundation=FOUNDATION, log=log)
        try:
            m.join(page={"kind": "tab"})
        except (TypeError, ValueError) as e:
            log("mesh: not joined (%s)" % e)
            return
        m.start(handle=_mesh_request, every=MESH_BEAT)
        _mesh = m


def _leave_mesh():
    global _mesh
    with _mesh_lock:
        m, _mesh = _mesh, None
    if m is not None:
        m.leave()


# ---------------------------------------------------------------------- commands

class CommandError(Exception):
    """An error the page shows: a stable code plus a human detail."""

    def __init__(self, code, detail=""):
        super().__init__(detail or code)
        self.code, self.detail = code, detail


def get_session(page):
    global _session
    with _session_lock:
        if _session is None:
            _session = session.Session(_storage_or_raise(), lambda: get_store(page).effective())
        return _session


def _cmd_hello(page, args):
    return {"version": VERSION, "settings": get_store(page).effective()}


def _cmd_settings_get(page, args):
    return get_store(page).effective()


def _cmd_settings_save(page, args):
    return get_store(page).update(args.get("settings"))   # update ignores anything but a dict


def _cmd_presets_list(page, args):
    return {"builtin": [p.as_dict() for p in presets.BUILTIN], "user": get_store(page).effective()["user_presets"]}


def _cmd_presets_save(page, args):
    raw, saved = args.get("preset"), []

    def change(cfg):   # read and written under the store's lock: another window's preset saved meanwhile stays
        users = presets.upsert(cfg["user_presets"], raw)
        saved.append(users[-1] if not (isinstance(raw, dict) and raw.get("id")) else next(u for u in users if u["id"] == raw["id"]))
        return {"user_presets": users}
    user = get_store(page).mutate(change)["user_presets"]
    return {"id": saved[0]["id"], "user": user}


def _cmd_presets_delete(page, args):
    pid = args.get("id")
    # its picked shape goes with it (None forgets one pick; the other picks, another window's too, stay)
    change = lambda cfg: {"user_presets": presets.delete(cfg["user_presets"], pid), "pocket_shapes": {pid: None}}
    return {"user": get_store(page).mutate(change)["user_presets"]}


def _cmd_project_load(page, args, msg_id):
    """UI thread: export the open project (export_3mf_copy is UI-thread only), then parse on a worker."""
    sess = get_session(page)
    plater = orca.host.plater()
    project, plate, live = _call(plater, "project_path") or "", _current_plate(), _live_values()
    job_id, source = sess.new_job()
    try:
        ok = plater.export_3mf_copy(source)
    except Exception as e:
        sess.cancel_load(job_id)
        raise CommandError("export_failed", str(e)) from None
    if ok is False or not os.path.isfile(source):
        sess.cancel_load(job_id)
        raise CommandError("export_failed", "OrcaSlicer did not write the project copy")

    def progress(done, total):
        page.post_message({"type": "progress", "job": job_id, "stage": "meshes", "done": done, "total": total})

    _worker(page, msg_id, lambda: sess.load(job_id, project, plate, live, progress))


def _cmd_project_apply(page, args, msg_id):
    sess = get_session(page)
    _worker(page, msg_id, lambda: sess.apply(args))


def _cmd_project_open(page, args):
    """UI thread: hand an applied copy (a .3mf directly in the storage folder) to OrcaSlicer."""
    path = args.get("path")
    folder = os.path.realpath(_storage_or_raise())
    real = os.path.realpath(path) if isinstance(path, str) else ""
    if not (real.endswith(".3mf") and os.path.isfile(real) and os.path.dirname(real) == folder):
        raise CommandError("bad_request", "only an applied copy in the plugin folder can be opened")
    try:
        opened = _open_in_orca(real)   # the checked file itself, not a link that could change later
    except PermissionError as e:   # OrcaSlicer asked whether Embedder may start a program, and the answer was No
        raise CommandError("open_denied", str(e)) from None
    except Exception as e:
        raise CommandError("open_failed", str(e)) from None
    return {"open": "asked" if opened else "none"}


# A settings save waits up to settings.LOCK_WAIT for another window's lock: never on the UI thread, and one at a time,
# in the order they were asked, so the last change made is the one kept.
# A daemon thread: quitting OrcaSlicer never waits for saves still queued behind another window's lock.
_settings_queue = queue.Queue()


def _settings_loop():
    while True:
        fn = _settings_queue.get()
        try:
            fn()
        except Exception as e:   # fn replies or logs itself; nothing may end the loop
            log("settings writer: %r" % e)
        finally:
            _settings_queue.task_done()


_settings_thread = None
_settings_thread_lock = threading.Lock()


def _settings_put(fn):
    """Queue fn() on the settings writer, started on the first save: never at import, which runs before the plugin
    has asked for threading and outside its audit scope."""
    global _settings_thread
    with _settings_thread_lock:
        if _settings_thread is None:
            _settings_thread = threading.Thread(target=_settings_loop, name="embedder-settings", daemon=True)
            _settings_thread.start()
    _settings_queue.put(fn)


def _settings_write(store, fn):
    """Run fn() on the settings writer; without a storage folder the store saves through the capability's config,
    which is UI-thread only and has no lock to wait for: then at once."""
    if store.path:
        _settings_put(fn)
    else:
        fn()


def _settings_cmd(cmd):
    def run(page, args, msg_id):
        store = get_store(page)   # resolved here: get_store may read the capability's config (UI thread)
        if store.path:
            _worker(page, msg_id, lambda: cmd(page, args), _settings_put)
        else:
            page.reply(msg_id, cmd(page, args))
    return run


def _worker(page, msg_id, fn, start=None):
    def run():
        try:
            page.reply(msg_id, fn())
        except settings.SettingsLocked as e:   # said on the page (as a failed save) and kept in the log
            log("settings: %s" % e.detail)
            page.reply(msg_id, error={"code": e.code, "detail": e.detail})
        except (session.SessionError, presets.PresetError) as e:
            page.reply(msg_id, error={"code": e.code, "detail": e.detail})
        except Exception as e:
            log("worker failed: %r" % e)
            try:
                page.reply(msg_id, error={"code": "internal", "detail": str(e)})
            except Exception as e2:   # the page is gone: nothing left to tell
                log("worker reply failed: %r" % e2)
    if start:
        start(run)
    else:
        threading.Thread(target=run, daemon=True).start()


def _copies_cmd(clear=False):
    def run(page, args, msg_id):
        job = get_session(page)  # resolve host storage on the UI thread
        fn = (lambda: job.clear_copies(args.get("confirmation"))) if clear else job.copies_status
        _worker(page, msg_id, fn, _settings_put)  # serialize listings and clears in request order
    return run


COMMANDS = {
    "hello": _cmd_hello,
    "settings.get": _cmd_settings_get,
    "presets.list": _cmd_presets_list,
    "project.open": _cmd_project_open,
}
# Mesh chunks and plans scan whole meshes: off the UI thread, so a big model and a drag never freeze OrcaSlicer.
ASYNC_COMMANDS = {"project.load": _cmd_project_load, "project.apply": _cmd_project_apply,
                  "mesh.chunk": lambda page, args, msg_id: _worker(page, msg_id, lambda: get_session(page).mesh_chunk(args)),
                  "pocket.plan": lambda page, args, msg_id: _worker(page, msg_id, lambda: get_session(page).plan(args)),
                  "pocket.auto_fridge": lambda page, args, msg_id: _worker(page, msg_id, lambda: get_session(page).auto_fridge(args)),
                  "copies.status": _copies_cmd(),
                  "copies.clear": _copies_cmd(clear=True),
                  "settings.save": _settings_cmd(_cmd_settings_save),
                  "presets.save": _settings_cmd(_cmd_presets_save),
                  "presets.delete": _settings_cmd(_cmd_presets_delete)}


# ====================================================================== Embedder tab

class EmbedderPage(orca.pages.PagesPluginCapabilityBase):
    def get_name(self):
        return "Embedder"

    def get_icon(self):
        """The icon file in the plugin storage folder (data_dir(), writable for the plugin); none without it.

        The brand tile at 40x40 RGBA with a transparent surround (OrcaSlicer draws it at 20 px). The host tries an .svg of the same name before the
        .png, so the file is not called embedder.png: 0.4.0 and earlier left an embedder.svg in this folder."""
        png = _asset("icon.png")
        for folder in [f for f in [_storage()] if f]:
            path = os.path.join(folder, "embedder-icon.png")
            try:
                try:
                    with open(path, "rb") as f:
                        same = f.read() == png
                except OSError:
                    same = False
                if not same:   # another OrcaSlicer window may read it meanwhile: never a half-written icon
                    tmp = "%s.%d-%d.tmp" % (path, os.getpid(), threading.get_ident())
                    try:
                        with open(tmp, "wb") as f:
                            f.write(png)
                        os.replace(tmp, path)
                    finally:
                        if os.path.exists(tmp):
                            os.remove(tmp)
                return path
            except OSError as e:
                log("icon: can't write %s (%s)" % (path, e))
        return ""

    def get_default_config(self):
        return {}

    def get_ui(self):
        return page_html(get_store(self).effective()["ui_language"])

    def reply(self, msg_id, result=None, error=None):
        if error is None:
            self.post_message({"type": "reply", "id": msg_id, "result": result})
        else:
            self.post_message({"type": "reply", "id": msg_id, "error": error})

    def on_message(self, data):
        if not isinstance(data, dict):
            return
        _storage()
        kind, msg_id = data.get("type"), data.get("id")
        if kind == "ui_language":
            value = data.get("value")

            def save():
                try:
                    store.update({"ui_language": value})
                except settings.SettingsLocked as e:
                    log("ui_language not saved: %s" % e.detail)
                except Exception as e:   # a notice with no reply: log it, never raise into OrcaSlicer's callback
                    log("ui_language not saved: %r" % e)
            try:
                store = get_store(self)
                _settings_write(store, save)
            except Exception as e:
                log("ui_language not saved: %r" % e)
            return
        if kind != "cmd":
            return
        cmd = data.get("cmd")
        args = data.get("args") if isinstance(data.get("args"), dict) else {}
        try:
            if cmd in ASYNC_COMMANDS:
                ASYNC_COMMANDS[cmd](self, args, msg_id)
                return
            if cmd not in COMMANDS:
                raise CommandError("unknown_command", str(cmd))
            self.reply(msg_id, COMMANDS[cmd](self, args))
        except settings.SettingsLocked as e:   # said on the page (as a failed save) and kept in the log
            log("command %s: %s" % (cmd, e.detail))
            self.reply(msg_id, error={"code": e.code, "detail": e.detail})
        except (CommandError, session.SessionError, presets.PresetError) as e:
            self.reply(msg_id, error={"code": e.code, "detail": e.detail})
        except Exception as e:
            log("command %s failed: %r" % (data.get("cmd"), e))
            self.reply(msg_id, error={"code": "internal", "detail": str(e)})

    def on_load(self):
        _storage()
        _join_mesh()

    def on_unload(self):
        _leave_mesh()


@orca.plugin
class Embedder(orca.base):
    def register_capabilities(self):
        _storage()
        # Work on project copies runs on the plugin's own threads; everything stays inside the storage folder.
        orca.request_permissions(threading=True)
        orca.register_capability(EmbedderPage)
