"""The Embedder job: load a project copy, serve its meshes, plan pockets and write the applied copy. Runs on the
plugin's worker threads or the UI thread as plugin.py decides; free of `orca` (the host is reached only through the
values plugin.py passes in)."""

import base64
import hashlib
import json
import math
import ntpath
import os
import re
import shutil
import stat
import sys
import threading
import time
import uuid
from dataclasses import dataclass, replace
from functools import cached_property

if os.name == "nt":   # imported with the module: a first import inside the plugin's scope writes bytecode (audited)
    import ctypes

import geometry
import pocket
import presets
import threemf

CHUNK_BYTES = 256 * 1024     # raw bytes per mesh chunk (before base64)
POINT_TOLERANCE = 1.0        # mm a clicked point may sit off its triangle's plane
LIVE_KEYS = ("layer_height", "initial_layer_print_height", "machine_pause_gcode", "print_sequence", "raft_layers",
             "printable_area")
GLOBAL_BLOCKS = ("by_object", "no_pause_gcode", "raft")
IGNORED_PAUSE = ("by_object", "no_pause_gcode")   # blocks under which a pause is not moved, only never run
# Applied copies: <project>-embedder-<YYYYmmdd-HHMMSS>-<id6>[-n].3mf; a copy of a copy keeps the first project name.
COPY_RE = re.compile(r"^(.*?)(?:-embedder-\d{8}-\d{6}-[0-9a-f]{6}(?:-\d+)?)+\.3mf$")
TMP_RE = re.compile(r"\.[0-9a-f]{8}\.tmp")   # threemf.tmp_name: "<copy>.<8 hex>.tmp"
KEEP_COPIES = 10             # older copies kept after an apply, besides the ones OrcaSlicer may have open
KEEP_DAYS = 30               # ...and none of them older than this
STALE_JOB_DAYS = 7           # another window's job folder or applied copy untouched this long is no longer in use
OWNER_SUFFIX = ".owner"      # <copy>.owner: "<pid> <mtime_ns> <sha256>" for the copy as published
READER_SUFFIX = ".reader-"   # <copy>.reader-<pid>: an OrcaSlicer process loaded the copy; a lease renewed while it runs
READ_SLACK = 1e-4            # mm; a height read back from a float32 mesh is off by up to ~3e-5 at 300 mm


class SessionError(Exception):
    """A refused request: `code` is stable for the page, `detail` is human text."""

    def __init__(self, code, detail=""):
        super().__init__(detail or code)
        self.code, self.detail = code, detail


@dataclass(frozen=True)
class Entry:
    """One build item (instance) on the job's plate."""
    item: object                 # threemf.Item
    obj: object                  # threemf.ModelObject
    instance: int                # n-th instance of the object
    meshes: tuple                # per part: (positions array('f'), indices array('I')) in the plate frame

    @cached_property
    def invalid_transform(self):
        return self.item.inverse_transform() is None

    @cached_property
    def normal_parts(self):
        return [(j, pos, idx) for j, (part, (pos, idx)) in enumerate(zip(self.obj.parts, self.meshes))
                if part.subtype == "normal_part" and len(pos) >= 9]

    @cached_property
    def bottom(self):
        return geometry.bottom_triangles(self.normal_parts)

    @cached_property
    def edges(self):
        return geometry.bottom_edges(self.bottom)

    @cached_property
    def mass(self):
        """(volume mm3, centre height mm, open edge count): a pure function of the meshes, so a racing double fill is harmless."""
        return (*geometry.mesh_mass_props(self.normal_parts), geometry.open_edge_count(self.normal_parts))


@dataclass(frozen=True)
class Copy:
    path: str
    device: int
    inode: int
    changed: int
    written: int
    size: int
    owner: int
    digest: str = ""

    @classmethod
    def verified(cls, path, st):
        pid, written, digest = _note(path, st.st_ctime_ns)
        if pid and digest and written == st.st_mtime_ns and stat.S_ISREG(st.st_mode):
            return cls(path, st.st_dev, st.st_ino, st.st_ctime_ns, written, st.st_size, pid, digest)
        return None

    def unchanged(self):
        try:
            return (self.verified(self.path, os.lstat(self.path)) == self
                    and _file_digest(self.path) == self.digest
                    and self.verified(self.path, os.lstat(self.path)) == self)
        except OSError:
            return False


@dataclass(frozen=True)
class Placement:
    """One physical insert on the plate. Its key is shared by all printable copies of the same cut."""
    obj: int
    insert: presets.Preset
    mode: str
    polarity: str
    point: tuple
    radius: float
    key: tuple = None
    top: float = None
    row: int = None

    def describe(self, job):
        e = job.entries[self.obj]
        return {"id": "%s:%s" % self.key if self.key else None, "object": self.obj, "object_id": e.obj.id,
                "object_name": e.obj.name, "instance": e.instance, "point": [_round(c) for c in self.point] if self.point else None,
                "label": self.insert.label, "kind": self.insert.kind, "insert": self.insert.as_dict(),
                "mode": self.mode, "polarity": self.polarity}


@dataclass(frozen=True)
class Job:
    id: str
    dir: str
    stem: str
    plate: int
    pkg: object                  # threemf.Package
    entries: tuple
    applied: bool = False        # written once: the copy is now the project; Load again before more pockets

    def copies(self, object_id):
        """How many instances of the object print on this plate (a negative part cuts each of them)."""
        return sum(1 for e in self.entries if e.obj.id == object_id and e.item.printable)

    @cached_property
    def retained(self):
        """Measure retained parts once in each instance, including open pockets with no pause."""
        known = {(p.object_id, p.id): p for p in self.pkg.embedder_parts()}
        out = []
        for i, e in enumerate(self.entries):
            for part, (pos, _) in zip(e.obj.parts, e.meshes):
                key = e.obj.id, part.id
                p = known.get(key)
                if not p:
                    continue
                if not pos:
                    out.append(Placement(i, p.insert, p.mode, p.polarity, (), 0, key))
                    continue
                box = self.pkg.meshes[part.file, part.id].bbox
                local = [(box[a] + box[a + 3]) / 2 for a in range(3)]
                if p.mode == "open":
                    local[2] -= pocket.OVERSHOOT / 2
                point = geometry.apply(geometry.mul(self.pkg.to_plate(e.item), part.matrix), local)
                radius = max(math.hypot(x - point[0], y - point[1]) for x, y in zip(pos[::3], pos[1::3]))
                insert = p.insert
                # Pre-tag projects have ambiguous labels. Never infer a built-in larger than the entire cut.
                if insert.builtin and max(insert.l, insert.w, insert.t) > math.hypot(2 * radius, max(pos[2::3]) - min(pos[2::3])) + READ_SLACK:
                    insert = presets.legacy(p.label)
                out.append(Placement(i, insert, p.mode, p.polarity, point, radius, key, max(pos[2::3])))
        return tuple(out)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _preview_key(args):
    # The bridge sends the revision explicitly. Also protect clients that resubmit a planned row unchanged.
    return _digest({"spin": 0, "center": False, **{k: v for k, v in args.items()
                    if k not in ("job", "others", "remove", "revision")}})


def _revision(p):
    return _digest([p.insert.as_dict(), p.mode, p.shape, p.turned, p.size, p.transform, p.pause_z, p.polarity])


def _bytes(arr):
    if sys.byteorder == "big":
        arr = type(arr)(arr.typecode, arr)
        arr.byteswap()
    return arr.tobytes()


def _float(value):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _number(args, key, default=None, low=-math.inf, high=math.inf):
    value = args.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
        raise SessionError("bad_request", "%s must be a number" % key)
    return float(value)


def _index(args, key, size):
    value = args.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < size:
        raise SessionError("bad_request", "%s is out of range" % key)
    return value


def _stem(project_path):
    name = os.path.basename(str(project_path or "").replace("\\", "/"))
    stem = os.path.splitext(name)[0].strip()
    # a copy of a copy keeps the first project name: drop every -embedder-<date>-<time>[-id6][-n] suffix
    stem = re.sub(r"(?:-embedder-\d{8}-\d{4,6}(?:-[0-9a-f]+)?(?:-\d+)?)+$", "", stem)
    return re.sub(r"[\x00-\x1f]", "", stem).strip() or "untitled"


def _units(text, windows):
    """What the file system counts: UTF-16 units on Windows, UTF-8 bytes elsewhere."""
    return len(text.encode("utf-16-le")) // 2 if windows else len(text.encode("utf-8"))


def _fit_stem(stem, storage, tail, windows=os.name == "nt"):
    """The start of `stem` that keeps <storage>/<stem><tail> and its temporary file within the limits: a name of 255
    bytes (POSIX) or UTF-16 units (Windows), and on Windows a whole path of 259 units (MAX_PATH less the NUL)."""
    room = 255 - _units(tail, windows) - threemf.TMP_SUFFIX_LEN
    if windows:
        nt = ntpath if os.name != "nt" else os.path   # a Windows path is measured as one even when tested elsewhere
        folder = nt.join(nt.abspath(storage), "")
        room = min(room, 259 - _units(folder, windows) - _units(tail, windows) - threemf.TMP_SUFFIX_LEN)
    cut = stem[:max(room, 0)]   # a code point takes at least one unit: the loop below never meets a huge name
    while cut and _units(cut, windows) > room:
        cut = cut[:-1]
    cut = cut.strip() or ("untitled" if _units("untitled", windows) <= room else "")
    if not cut:
        raise SessionError("path_too_long", storage)
    return cut


class Session:
    def __init__(self, storage, settings_fn):
        self.storage, self.settings_fn = storage, settings_fn
        self.lock = threading.Lock()
        self.job = None          # the loaded project; it stays usable until a newer load succeeds
        self.pending = None      # id of the load in flight: its export or parse may still fail
        self.writing = False
        self.committed = None  # digest of the job and exact request, and its saved result
        self.previews = {}
        self.written = set()     # copies applied in this OrcaSlicer session: any of them may be open
        self.mine = set()        # job folders this window made; another window's are its own to clean
        self.reading = None      # the applied copy the loaded project is (any window's): its lease keeps it
        self.confirmation = None  # only the exact copies last offered to this page can be cleared

    # -------------------------------------------------------------- lifecycle

    def new_job(self):
        """A fresh job folder; returns (job id, path the project copy goes to). The loaded job stays current until
        this one loads, so a failed export or parse leaves the project on screen working."""
        job_id = uuid.uuid4().hex[:12]
        folder = os.path.join(self.storage, "jobs", job_id)
        with self.lock:   # under the lock: a load finishing now must not list this folder as old
            if self.writing:
                raise SessionError("apply_busy")
            os.makedirs(folder)
            self.pending = job_id
            self.mine.add(job_id)
        return job_id, os.path.join(folder, "source.3mf")

    def _current(self, job_id):
        with self.lock:
            job = self.job
        if job is None or job.id != job_id or job.applied:
            raise SessionError("stale_job", "the project was loaded again or already applied; load it once more")
        return job

    def _is_current(self, job_id):
        with self.lock:
            return self.job is not None and self.job.id == job_id

    def _is_pending(self, job_id):
        with self.lock:
            return self.pending == job_id

    def cancel_load(self, job_id):
        with self.lock:
            if self.pending == job_id:
                self.pending = None

    def load(self, job_id, project_path, plate, live, progress=None):
        try:
            return self._load(job_id, project_path, plate, live, progress)
        finally:
            self.cancel_load(job_id)

    def _load(self, job_id, project_path, plate, live, progress):
        """Parse the copy in the job folder. `live`: preset values for settings the project does not carry."""
        if not self._is_pending(job_id):
            raise SessionError("stale_job", "a newer load replaced this one")
        folder = os.path.join(self.storage, "jobs", job_id)
        try:
            pkg = threemf.read(os.path.join(folder, "source.3mf"), {k: live.get(k) for k in LIVE_KEYS if k in live})
            entries = self._entries(pkg, plate, progress)
        except threemf.ThreeMFError as e:
            if not self._is_pending(job_id):
                raise SessionError("stale_job", "a newer load replaced this one") from None
            raise SessionError(e.code, e.detail) from None
        except OSError:
            if not self._is_pending(job_id):
                raise SessionError("stale_job", "a newer load replaced this one") from None
            raise
        loaded = Job(job_id, folder, _stem(project_path), plate, pkg, entries)
        jobs = os.path.join(self.storage, "jobs")
        with self.lock:
            if self.pending != job_id:
                raise SessionError("stale_job", "a newer load replaced this one")
            self.job, self.pending = loaded, None
            self.previews.clear()
            old = [os.path.join(jobs, n) for n in os.listdir(jobs) if n != job_id and (n in self.mine or _stale(os.path.join(jobs, n)))]
            self.mine = {job_id}
            was, self.reading = self.reading, self._copy_path(project_path)
        if was and was != self.reading:
            _forget(_lease(was))
        if self.reading:
            _renew(self.reading)
        if old:   # off this thread; a worker still reading one of them gets stale_job
            threading.Thread(target=lambda: [shutil.rmtree(d, ignore_errors=True) for d in old], daemon=True).start()
        return self._describe(loaded)

    def _copy_path(self, project_path):
        """The applied copy in storage that `project_path` names, or None."""
        path = str(project_path or "")
        if not COPY_RE.match(os.path.basename(path)):
            return None
        same = lambda a, b: os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))
        return os.path.join(self.storage, os.path.basename(path)) if same(os.path.dirname(path), self.storage) else None

    def _entries(self, pkg, plate, progress):
        out, seen = [], {}
        items = [i for i in pkg.items if i.plate == plate]
        for n, item in enumerate(items):
            obj = pkg.objects[item.object_id]
            meshes = tuple(pkg.plate_mesh(item, p) for p in obj.parts)
            out.append(Entry(item, obj, seen.get(obj.id, 0), meshes))
            seen[obj.id] = seen.get(obj.id, 0) + 1
            if progress:
                progress(n + 1, len(items))
        return tuple(out)

    # -------------------------------------------------------------- describing

    def _settings(self, pkg):
        def text(key):
            v = pkg.setting(key)
            return "" if v is None else str(v)
        raft = _float(text("raft_layers")) or 0
        return {"layer_height": _float(text("layer_height")), "first_layer_height": _float(text("initial_layer_print_height")),
                "pause_gcode": bool(text("machine_pause_gcode").strip()), "print_sequence": text("print_sequence") or "by layer",
                "raft_layers": int(raft)}

    def _raft(self, job, obj):
        """The raft this object prints on: its own raft_layers when set (0 included), else the project's. OrcaSlicer
        reads the object's value (Slicing.cpp: params.base_raft_layers = object_config.raft_layers)."""
        own = _float(obj.raft_layers)
        return own if own is not None else self._settings(job.pkg)["raft_layers"]

    def _global_blocks(self, job):
        s = self._settings(job.pkg)
        seq = job.pkg.plate_meta.get(job.plate, {}).get("print_sequence") or s["print_sequence"]
        objs = [e.obj for e in job.entries] or [None]   # an empty plate: the project's raft alone
        hits = {"by_object": seq.strip().lower() == "by object", "no_pause_gcode": not s["pause_gcode"],
                "raft": all((s["raft_layers"] if o is None else self._raft(job, o)) > 0 for o in objs)}
        return [code for code in GLOBAL_BLOCKS if hits[code]]

    def _object_block(self, job, entry):
        blocks = self._global_blocks(job)
        return blocks[0] if blocks else self._own_block(job, entry)

    def _own_block(self, job, entry):
        """What keeps embedded pockets off this object in particular (the project-wide reasons aside)."""
        if self._raft(job, entry.obj) > 0:   # a raft lifts the object off the layer grid
            return "raft"
        # an instance parked off every plate (plate None) prints nowhere: it needs no pause
        if any(i.plate not in (job.plate, None) for i in job.pkg.items if i.object_id == entry.obj.id):
            return "instances_other_plate"
        if job.pkg.variable_layers(entry.obj.id):
            return "variable_layer_height"
        return None

    def _describe(self, job):
        pkg = job.pkg
        first = {e.obj.id: e for e in job.entries if not e.instance}
        differing = {oid for oid in first if not pkg.instances_rigid(oid)}
        objects = []
        for k, e in enumerate(job.entries):
            parts = []
            for j, (p, (pos, idx)) in enumerate(zip(e.obj.parts, e.meshes)):
                pb, ib = len(pos) * 4, len(idx) * 4
                parts.append({"part": j, "id": p.id, "name": p.name, "subtype": p.subtype,
                              "embedder": bool(threemf.PART_NAME_RE.match(p.name)) and p.subtype == "negative_part",
                              "vertices": len(pos) // 3, "triangles": len(idx) // 3, "pos_bytes": pb, "idx_bytes": ib,
                              "pos_chunks": max(1, math.ceil(pb / CHUNK_BYTES)), "idx_chunks": max(1, math.ceil(ib / CHUNK_BYTES))})
            info = {"object": k, "id": e.obj.id, "name": e.obj.name, "item": e.item.index, "instance": e.instance,
                    "cut": pkg.has_cut_connectors(e.obj.id), "embedded_block": self._object_block(job, e), "parts": parts}
            if e.invalid_transform:
                info["blocked_for_both"] = "invalid_transform"
            elif e.obj.id in differing:
                info["blocked_for_both"] = "instances_differ"
            objects.append(info)
        kept_block = {oid: self._kept_block(job, e, self._grid(job, e)) for oid, e in first.items()}
        kept = self._kept_pauses(job, set(), skip_blocked=True)
        existing = []
        for x in job.retained:
            e = job.entries[x.obj]
            if e.instance:
                continue
            block = kept_block[e.obj.id] if x.mode == "embedded" else None
            pair = kept.get(x.key)
            existing.append({**x.describe(job), "name": next(part.name for part in e.obj.parts if part.id == x.key[1]),
                             "block": block, "copies": job.copies(e.obj.id),
                             **(self._pause(job, *pair) if pair else {})})
        schedule = pocket.pauses([p for p, _ in kept.values()], self._user_layers(job), [n for _, n in kept.values()])[0]
        refresh = bool(kept) and not any(x["block"] for x in existing) and self._changed(job, schedule)
        return {"job": job.id, "name": job.stem, "plate": job.plate, "plates": pkg.plate_count,
                "config_source": pkg.config_source, "settings": self._settings(pkg), "blocks": self._global_blocks(job),
                "objects": objects, "chunk_bytes": CHUNK_BYTES,
                "existing": existing, "refresh_pauses": refresh,
                "pauses": [{"top_z": l.top_z, "type": l.type, "extra": l.extra, "embedder": l.embedder}
                           for l in pkg.layers if l.plate == job.plate]}

    # -------------------------------------------------------------- meshes

    def mesh_chunk(self, args):
        job = self._current(args.get("job"))
        entry = job.entries[_index(args, "object", len(job.entries))]
        j = _index(args, "part", len(entry.meshes))
        kind = args.get("kind")
        if kind not in ("pos", "idx"):
            raise SessionError("bad_request", "kind is pos or idx")
        arr = entry.meshes[j][0 if kind == "pos" else 1]
        size = len(arr) * arr.itemsize
        chunks = max(1, math.ceil(size / CHUNK_BYTES))
        i = _index(args, "i", chunks)
        per = CHUNK_BYTES // arr.itemsize   # only this chunk is copied: the whole array per chunk was quadratic
        return {"i": i, "chunks": chunks, "bytes": size,
                "data": base64.b64encode(_bytes(arr[i * per:(i + 1) * per])).decode("ascii")}

    # -------------------------------------------------------------- planning

    def _grid(self, job, entry):
        s = self._settings(job.pkg)
        height = _float(entry.obj.layer_height) or s["layer_height"]
        try:
            return pocket.Grid(s["first_layer_height"] or height, height)
        except (TypeError, ValueError):
            return None

    def _usable_entry(self, job, args):
        obj_idx = _index(args, "object", len(job.entries))
        entry = job.entries[obj_idx]
        if job.pkg.has_cut_connectors(entry.obj.id):
            raise SessionError("cut_object", entry.obj.name)   # the detail is the name: the page writes the sentence
        if not job.pkg.has_settings:
            raise SessionError("no_model_settings", "the project has no model_settings.config")
        if entry.obj.plain:
            raise SessionError("unsupported_object", entry.obj.name)
        if entry.invalid_transform:
            raise pocket.Blocked("invalid_transform")
        return obj_idx, entry

    def _request(self, job, args, cfg=None):
        cfg = self.settings_fn() if cfg is None else cfg
        _, entry = self._usable_entry(job, args)
        j = _index(args, "part", len(entry.meshes))
        part = entry.obj.parts[j]
        if part.subtype != "normal_part":
            raise SessionError("bad_part", "pockets go on model parts only")
        pos, idx = entry.meshes[j]
        t = _index(args, "tri", len(idx) // 3)
        corners = [tuple(pos[3 * idx[3 * t + c] + a] for a in range(3)) for c in range(3)]
        try:
            normal = geometry.triangle_normal(*corners)
        except ValueError:
            raise SessionError("bad_triangle", "the face has no area") from None
        point = args.get("point")
        if not (isinstance(point, list) and len(point) == 3):
            raise SessionError("bad_request", "point is [x, y, z]")
        point = tuple(_number({"v": v}, "v") for v in point)
        if abs(sum((p - c) * n for p, c, n in zip(point, corners[0], normal))) > POINT_TOLERANCE:
            raise SessionError("bad_point", "the point is not on the face")
        center = args.get("center", False)
        if not isinstance(center, bool):
            raise SessionError("bad_request", "center is true or false")
        if center:   # the middle of the flat face that was clicked; the click itself when the middle is off the face
            point = geometry.face_centre(pos, idx, t, normal) or point
        try:
            insert = presets.resolve(args, cfg.get("user_presets"))
        except presets.PresetError as e:
            raise SessionError(e.code, e.detail) from None
        cover = cfg["cover_nfc"] if insert.kind == "nfc" else cfg["cover_magnet"]
        if args.get("cover") is not None:
            cover = _number(args, "cover", low=0, high=10)
        spin = _number(args, "spin", 0)
        polarity = args.get("polarity")
        if polarity is not None and (polarity not in ("N", "S") or insert.kind != "magnet"):
            raise SessionError("bad_request", "polarity is N or S for magnets")
        return entry, j, pocket.Request(insert, args.get("mode"), point, normal, spin, cover, args.get("pocket_shape"), polarity)

    def _context(self, job, entry, cfg=None):
        block = self._object_block(job, entry)
        cfg = self.settings_fn() if cfg is None else cfg
        grid = self._grid(job, entry)
        return pocket.Context(grid=grid or pocket.Grid(1.0, 1.0), xy_clearance=cfg["xy_clearance"], z_clearance=cfg["z_clearance"],
                              block=block, instances_rigid=job.pkg.instances_rigid(entry.obj.id)), grid

    def _plan_one(self, job, args, cfg=None):
        """(entry, Pocket) or raises pocket.Blocked / SessionError."""
        return self._plan_at(job, args, cfg)[:2]

    def _plan_at(self, job, args, cfg=None, scan=True):
        """(entry, Pocket, the point it was planned at: the face's middle under center). scan=False skips the mesh
        scan for breaks_surface: a neighbour is planned only for its place, size and hold."""
        if not isinstance(args, dict):
            raise SessionError("bad_request", "a pocket is an object")
        entry, j, req = self._request(job, args, cfg)
        ctx, grid = self._context(job, entry, cfg)
        if req.mode == "embedded" and grid is None:
            raise pocket.Blocked("no_layer_height", "the layer height is unknown")
        p = pocket.plan(req, ctx)
        wall = pocket.FRIDGE_WALL if args.get("fridge") is True else pocket.INSET
        if scan:
            breaks = pocket.breaks_surface(p, *entry.meshes[j], wall)
            if not breaks and args.get("fridge") is True and p.face == "bottom":
                outline = geometry.hull(v[:2] for v in p.world_mesh()[0])
                breaks = any(not geometry.separated(outline, edge, wall) for edge in entry.edges.get(j, ()))
            if breaks:
                p = replace(p, warnings=p.warnings + ("breaks_surface",))
        return entry, p, req.point

    @staticmethod
    def _relative(job, source, target):
        return geometry.mul(job.pkg.to_plate(target.item), geometry.inverse(job.pkg.to_plate(source.item)))

    def _on_instance(self, job, p, source, target):
        if source is target:
            return p
        relative = self._relative(job, source, target)
        return replace(p, transform=geometry.mul(relative, p.transform))

    def _placements(self, job, rows, removed):
        out = []
        for row, (args, p) in enumerate(rows):
            source = job.entries[args["object"]]
            for i, target in enumerate(job.entries):
                if source.obj.id == target.obj.id and target.item.printable:
                    centre, radius = pocket.reach(self._on_instance(job, p, source, target))
                    out.append(Placement(i, p.insert, p.mode, p.polarity, centre, radius, row=row))
        out.extend(x for x in job.retained if x.point and x.key not in removed and job.entries[x.obj].item.printable)
        return out

    @staticmethod
    def _near(placements):
        pairs = pocket.near_pairs([(x.insert.kind, x.point, x.radius) for x in placements])
        return {placements[i].row for pair in pairs for i in pair}

    def _cut_block(self, job, entry, p, args, others, removed):
        fridge = args.get("fridge") is True
        if (fridge or p.mode == "open") and "breaks_surface" in p.warnings:
            return "breaks_surface"
        wall = pocket.FRIDGE_WALL if fridge else pocket.INSET
        for part, (pos, idx) in zip(entry.obj.parts, entry.meshes):
            if part.subtype == "negative_part" and (entry.obj.id, part.id) not in removed and pos \
                    and pocket.intersects_cut(p, pos, idx, wall):
                return "intersects_cut"
        for a, other in others:
            source = job.entries[a["object"]]
            if source.obj.id == entry.obj.id:
                q = self._on_instance(job, other, source, entry)
                if pocket.overlap(p, q, pocket.FRIDGE_WALL if a.get("fridge") is True else wall):
                    return "intersects_cut"
        return None

    @staticmethod
    def _removals(args):
        remove = args.get("remove", [])
        if not isinstance(remove, list) or not all(isinstance(r, str) and r.count(":") == 1 for r in remove):
            raise SessionError("bad_request", "remove names <object id>:<part id>")
        return list(dict.fromkeys(tuple(r.split(":")) for r in remove))

    def _preview(self, job, args, p):
        revision = _revision(p)
        with self.lock:
            if self.job is job:
                self.previews[_preview_key(args)] = revision
        source = job.entries[args["object"]]
        copies = job.copies(source.obj.id)
        instances = [{"object": i, "matrix": self._relative(job, source, e)} for i, e in enumerate(job.entries)
                     if e is not source and e.obj.id == source.obj.id and e.item.printable]
        return {**_describe_pocket(p), "revision": revision, "copies": copies, **self._pause(job, p, copies),
                "instances": instances}

    def plan(self, args):
        job = self._current(args.get("job"))
        cfg = self.settings_fn()   # read once: the pocket and its neighbours with the same settings
        try:
            entry, p, point = self._plan_at(job, args, cfg)
        except pocket.Blocked as e:
            return {"blocked": {"code": e.code, "detail": e.detail}, "preview": None, "mode": args.get("mode")}
        preview = self._preview(job, args, p)
        warnings = list(p.warnings)
        if preview["suppressed"]:
            warnings.append(preview["suppressed"])
        others = args.get("others") or []
        if not isinstance(others, list):
            raise SessionError("bad_request", "others is a list")
        planned = self._plan_quiet(job, others, cfg)   # (args, Pocket): each neighbour once, without the mesh scan
        removed = self._removals(args)
        block = self._cut_block(job, entry, p, args, planned, removed)
        if 0 in self._near(self._placements(job, [(args, p)] + planned, removed)):
            warnings.append("nfc_near_magnet")
        if args.get("fridge") is True:
            marked = [(args, p)] + [(o, q) for o, q in planned if o.get("fridge") is True]
            warnings += self._fridge_warnings(job, marked, cfg)[0]
        return {**preview, "point": [round(v, 6) for v in point],
                "warnings": warnings, "blocked": {"code": block, "detail": ""} if block else None}

    @staticmethod
    def _hold_choice(args, cfg):
        """(grade, surface): the request's own when valid, else Settings."""
        for key, table in (("magnet_grade", pocket.MAGNET_GRADE_FACTORS), ("fridge_surface", pocket.FRIDGE_SURFACE_FACTORS)):
            v = args.get(key)
            if v is not None and not (isinstance(v, str) and v in table):   # never swap in the Settings value silently
                raise SessionError("bad_request", "%s is one of %s" % (key, ", ".join(table)))
        return args.get("magnet_grade") or cfg.get("magnet_grade", "N35"), args.get("fridge_surface") or cfg.get("fridge_surface", "steel")

    def _hold_inputs(self, job, entry):
        """(volume mm3, centre height mm, span mm, infill %, density g/cm3, uncertain). `uncertain`: the mesh is open or
        has no volume, or the infill or filament density was not in the project and a default stood in."""
        first = lambda v: v[0] if isinstance(v, list) and v else v
        project = job.pkg.project
        raw_infill = first(project.get("sparse_infill_density"))
        infill = _float(str(raw_infill).rstrip("%").strip()) if raw_infill is not None else None
        raw_density, kind = first(project.get("filament_density")), first(project.get("filament_type"))
        known_density = pocket.filament_density(raw_density, kind, None) is not None
        vol_mm3, z_com_mm, open_edges = entry.mass
        xs = [c[0] for _, _, cs, _ in entry.bottom for c in cs]
        ys = [c[1] for _, _, cs, _ in entry.bottom for c in cs]
        span_mm = max(1.0, max(xs) - min(xs), max(ys) - min(ys))
        uncertain = vol_mm3 <= 1e-9 or open_edges > 0 or infill is None or not known_density
        return vol_mm3, z_com_mm, span_mm, 15.0 if infill is None else infill, pocket.filament_density(raw_density, kind), uncertain

    def _fridge_warnings(self, job, marked, cfg=None):
        """One list of hold advisories per `(args, Pocket)` of `marked`, which are the pockets auto_fridge placed
        (args carry fridge: true). Pockets on one object count together: advisory only, the estimate is uncalibrated."""
        cfg = self.settings_fn() if cfg is None else cfg
        out = [[] for _ in marked]
        groups = {}
        for i, (a, p) in enumerate(marked):
            self._hold_choice(a, cfg)
            if p.insert.kind == "magnet":   # an NFC tag or nut edited in has no pull to judge
                groups.setdefault(a["object"], []).append(i)
        for obj, ids in groups.items():
            if not job.entries[obj].bottom:   # no bottom face to size against: say so rather than stay silent
                for i in ids:
                    out[i] = ["hold_uncertain"]
                continue
            vol, z_com, span, infill, density, uncertain = self._hold_inputs(job, job.entries[obj])
            shear = pull = 0.0   # each pocket counts with its own insert, cover, grade and surface
            thin_strong = False
            req_n = pocket.required_hold_n(vol, z_com, span, infill, density)
            for i in ids:
                a, p = marked[i]
                grade, surface = self._hold_choice(a, cfg)
                cover = 0.0 if p.mode == "open" else float(p.cover or 0.0)
                shear += pocket.magnet_shear_hold_n(p.insert, cover, grade, surface)
                one = pocket.magnet_pull_n(p.insert, cover, grade, surface)
                pull += one
                thin_strong = thin_strong or (p.mode == "embedded" and cover <= 0.45 and one > 25.0)
            ws = (["hold_uncertain"] if uncertain else []) + (["weak_magnet_hold"] if shear < req_n else [])
            if pull > 60.0 or thin_strong:
                ws.append("excessive_magnet_hold")
            for i in ids:
                out[i] = ws
        return out

    def _auto_fridge_for_object(self, job, obj_idx, args, raw_count, spread, insert, cfg, others, removed):
        try:
            _, entry = self._usable_entry(job, {"object": obj_idx})
        except pocket.Blocked as exc:
            raise SessionError("pocket_blocked", exc.code) from None
        normal_parts = entry.normal_parts
        if not normal_parts:
            raise SessionError("bad_part", "object has no normal model parts")
        down_tris = entry.bottom
        if not down_tris:
            raise SessionError("bad_part", "no bottom face found on this object")

        mode = args.get("mode", "embedded")
        if mode not in pocket.MODES or args.get("pocket_shape") is not None and args["pocket_shape"] not in pocket.SHAPES:
            raise SessionError("bad_request", "unknown mode or pocket shape")
        context, grid = self._context(job, entry, cfg)
        if not context.instances_rigid:
            raise SessionError("pocket_blocked", "instances_differ")
        if mode == "embedded" and (context.block or not grid):
            raise SessionError("pocket_blocked", context.block or "no_layer_height")
        cover = args.get("cover")
        if cover is None:
            cover = min(cfg["cover_magnet"], 0.4)
        else:
            cover = _number(args, "cover", low=0, high=10)

        grade, surface = self._hold_choice(args, cfg)
        vol_mm3, z_com_mm, span_mm, infill_pct, density, _ = self._hold_inputs(job, entry)
        cover_eff = 0.0 if mode == "open" else float(cover)
        needed_count, _, _ = pocket.required_fridge_magnets(vol_mm3, z_com_mm, span_mm, insert, cover_eff, infill_pct, grade, surface, density)

        reference = pocket.Request(insert, "open", (0, 0, 0), (0, 0, -1), _number(args, "spin", 0), cover, args.get("pocket_shape"))
        span = pocket.plan(reference, context).span()
        targets = pocket.fridge_targets(down_tris, insert, cfg["xy_clearance"], span, raw_count, spread, needed_count)
        pocket_r = max(span) / 2

        def build_args(part_j, tri_t, pt, item_mode):
            out = {"object": obj_idx, "part": part_j, "tri": tri_t, "point": pt, "mode": item_mode}
            if isinstance(args.get("custom"), dict):
                out["custom"] = args["custom"]
            else:
                out["preset"] = insert.id
            if args.get("spin"):
                out["spin"] = args["spin"]
            if args.get("polarity") is not None:
                out["polarity"] = args["polarity"]
            if item_mode == "embedded" and cover is not None:
                out["cover"] = float(cover)
            if args.get("pocket_shape"):
                out["pocket_shape"] = args["pocket_shape"]
            out["fridge"] = True   # the page and apply group these pockets to re-check the hold advisory
            if args.get("magnet_grade") in pocket.MAGNET_GRADE_FACTORS:
                out["magnet_grade"] = args["magnet_grade"]
            if args.get("fridge_surface") in pocket.FRIDGE_SURFACE_FACTORS:
                out["fridge_surface"] = args["fridge_surface"]
            return out

        planned_entries, occupied = [], list(others)
        directions = ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (-0.7, 0.7), (0.7, -0.7), (-0.7, -0.7))
        def candidates(tx, ty):
            margin = pocket_r + pocket.FRIDGE_WALL
            first = geometry.snap_to_bottom(tx, ty, down_tris, margin)
            yield first
            x, y, _ = first[2]
            for step in (pocket_r * 0.85, pocket_r * 1.5):
                for dx, dy in directions:
                    yield geometry.snap_to_bottom(x + dx * step, y + dy * step, down_tris, margin)

        for tx, ty in targets:
            for part_j, tri_t, pt in candidates(tx, ty):
                p_args = build_args(part_j, tri_t, pt, mode)
                try:
                    _, p, point = self._plan_at(job, p_args, cfg)
                except pocket.Blocked:
                    continue
                # Snapping and nudging can change both the orientation and the distance to neighbouring cuts.
                if self._cut_block(job, entry, p, p_args, occupied, removed):
                    continue
                planned_entries.append((p_args, p, point))
                occupied.append((p_args, p))
                break

        near = self._near(self._placements(job, [(a, p) for a, p, _ in planned_entries] + others, removed))
        hold = self._fridge_warnings(job, [(a, p) for a, p, _ in planned_entries], cfg)
        staged_out = []
        for idx_i, (p_args, p, point) in enumerate(planned_entries):
            preview = self._preview(job, p_args, p)
            warnings = list(p.warnings)
            if preview["suppressed"]:
                warnings.append(preview["suppressed"])
            if idx_i in near:
                warnings.append("nfc_near_magnet")
            warnings += hold[idx_i]
            plan_res = {**preview, "point": [round(v, 6) for v in point],
                        "warnings": warnings, "blocked": None}
            staged_out.append({"args": p_args, "plan": plan_res})
        return staged_out

    def auto_fridge(self, args):
        """Plan 1, 2, 3, or 4 symmetric bottom-face fridge magnet pockets on one or all objects."""
        job = self._current(args.get("job"))
        raw_count = args.get("count", "auto")
        if raw_count != "auto" and raw_count is not None:
            if isinstance(raw_count, bool) or not isinstance(raw_count, int) or not 1 <= raw_count <= 8:
                raise SessionError("bad_request", "count is auto or 1..8")
        spread = _number(args, "spread", 0.28, low=0.10, high=0.45)
        cfg = self.settings_fn()   # read once: every pocket of one answer with the same settings

        resolve_args = dict(args)
        if resolve_args.get("preset") is None and resolve_args.get("custom") is None:
            resolve_args["preset"] = "magnet-disc-6x2"
        try:
            insert = presets.resolve(resolve_args, cfg.get("user_presets"))
        except presets.PresetError as e:
            raise SessionError(e.code, e.detail) from None
        if insert.kind != "magnet":   # the hold estimate and the buttons are for fridge magnets
            raise SessionError("not_magnet", insert.label)

        self._hold_choice(args, {})   # a named grade or surface that is not one of ours is refused, not replaced
        others = args.get("others", [])
        if not isinstance(others, list):
            raise SessionError("bad_request", "others is a list")
        planned, removed = self._plan_quiet(job, others, cfg), self._removals(args)
        all_objects = args.get("object") == "all"
        objects = range(len(job.entries)) if all_objects else [_index(args, "object", len(job.entries))]
        if not objects:
            raise SessionError("bad_request", "no objects in project")
        staged_out, skipped, first_err, seen = [], [], None, set()
        for obj_idx in objects:
            entry = job.entries[obj_idx]
            if entry.obj.id in seen:   # a pocket cuts every instance
                continue
            seen.add(entry.obj.id)
            try:
                got = self._auto_fridge_for_object(job, obj_idx, args, raw_count, spread, insert, cfg, planned, removed)
                if not got:
                    raise SessionError("no_fridge_spot", "no magnet pocket fits on the bottom")
            except SessionError as exc:
                if not all_objects:
                    raise
                first_err = first_err or exc
                skipped.append({"object": obj_idx, "name": entry.obj.name, "code": exc.code, "detail": exc.detail})
                continue
            staged_out.extend(got)
            if isinstance(raw_count, int) and len(got) < raw_count:
                skipped.append({"object": obj_idx, "name": entry.obj.name, "code": "no_fridge_spot", "placed": len(got)})
        if not staged_out and first_err:
            raise first_err
        return {"items": staged_out, "count": len(staged_out), "short": bool(skipped), "skipped": skipped}

    def _plan_quiet(self, job, many, cfg=None):
        """(args, Pocket) for each pocket of `many` that plans; the rest are skipped. No mesh scan."""
        out = []
        for args in many:
            try:
                out.append((args, self._plan_at(job, args, cfg, scan=False)[1]))
            except (pocket.Blocked, SessionError):
                continue
        return out

    # -------------------------------------------------------------- applying

    def _user_layers(self, job):
        """Heights on the job's plate that carry someone else's custom G-code."""
        return [l.top_z for l in job.pkg.layers if l.plate == job.plate and not l.embedder]

    def _pause(self, job, p, copies):
        """Only announce a stop the copy can make. Keep the target for diagnostics and future grid changes."""
        target, reason = _round(p.pause_z), None
        if target is not None:
            if not copies:
                reason = "not_printing"
            elif pocket.pause_taken(target, self._user_layers(job)):
                reason = "existing_gcode_at_layer"
            elif set(self._global_blocks(job)).intersection(IGNORED_PAUSE):
                reason = "pause_will_not_run"
        return {"target_z": target, "pause_z": None if reason else target, "suppressed": reason}

    @staticmethod
    def _changed(job, schedule):
        saved = sorted((round(l.top_z, 6), l.extra) for l in job.pkg.layers if l.plate == job.plate and l.embedder)
        return saved != sorted(schedule)

    def _kept_pauses(self, job, removed, skip_blocked=False):
        """One pause per retained part. The other instances count towards the inserts at that pause."""
        out = {}
        for x in job.retained:
            e = job.entries[x.obj]
            if e.instance or x.mode != "embedded" or x.top is None or x.key in removed:
                continue
            grid = self._grid(job, e)
            block = self._kept_block(job, e, grid)
            if block:
                if skip_blocked:
                    continue
                raise SessionError("kept_blocked", "%s: %s" % (e.obj.name, block))
            p = pocket.Pocket(x.insert, "embedded", "", "", (0, 0, 0), geometry.IDENTITY,
                              pause_z=grid.closing(x.top - READ_SLACK), polarity=x.polarity)
            out[x.key] = p, job.copies(e.obj.id)
        return out

    def _kept_block(self, job, e, grid):
        """Why a pause for a kept embedded pocket of this object would land in the wrong place or be lost, or None.
        By object and no pause G-code are left out: the pause is written as before and simply never runs, so they are
        no reason to stop an Apply that only adds open pockets or removes others."""
        hits = [b for b in self._global_blocks(job) if b not in IGNORED_PAUSE]
        return (hits[0] if hits else self._own_block(job, e)) \
            or (None if job.pkg.instances_rigid(e.obj.id) else "instances_differ") or (None if grid else "no_layer_height")

    def _write(self, job, adds, remove, pauses):
        """Write <storage>/<stem>-embedder-<YYYYmmdd-HHMMSS>-<id6>.3mf; a name taken in the meantime gets -2, -3...
        threemf.write never replaces a file, so the name is claimed atomically."""
        tail = "-embedder-%s-%s" % (time.strftime("%Y%m%d-%H%M%S"), job.id[:6])
        # budget for the longest name tried (-99.3mf) and its temporary file, so every collision retry fits
        base = os.path.join(self.storage, _fit_stem(job.stem, self.storage, tail + "-99.3mf") + tail)
        digest = None

        def remember(tmp):
            nonlocal digest
            digest = _file_digest(tmp)

        for n in range(1, 100):
            out = base + (".3mf" if n == 1 else "-%d.3mf" % n)
            try:
                ids, cleanup_failed = threemf.write(job.pkg, out, job.plate, adds, remove, pauses, before_publish=remember)
                return out, ids, cleanup_failed, digest
            except threemf.ThreeMFError as e:
                if e.code != "exists":
                    raise SessionError(e.code, e.detail) from None
            except OSError:
                if not self._is_current(job.id):
                    raise SessionError("stale_job", "a newer load replaced this one") from None
                raise
        raise SessionError("exists", base)

    def apply(self, args):
        request = _digest(args)
        with self.lock:
            if self.committed and self.committed[0] == request:
                return self.committed[1]
            if self.writing:
                raise SessionError("apply_busy")
            job = self.job
            if job is None or job.id != args.get("job") or job.applied:
                raise SessionError("stale_job")
            if self.pending:
                raise SessionError("load_busy")
            self.writing = True
        try:
            result = self._apply_once(job, args)
            with self.lock:
                self.committed = request, result
            return result
        finally:
            with self.lock:
                self.writing = False

    def _apply_once(self, job, args):
        many, remove = args.get("pockets", []), self._removals(args)
        if not isinstance(many, list):
            raise SessionError("bad_request", "pockets must be a list")
        cfg = self.settings_fn()   # read once: a save from another window mid-Apply never mixes two settings in one copy
        planned, earlier = [], []
        for n, a in enumerate(many):
            if not isinstance(a, dict):
                raise SessionError("bad_request", "a pocket is an object")
            with self.lock:
                revision = a.get("revision")
                if revision is None:
                    revision = self.previews.get(_preview_key(a))
            try:
                entry, p = self._plan_one(job, a, cfg)
            except SessionError as e:
                if revision is not None and e.code == "unknown_preset":
                    raise SessionError("stale_preview") from None
                raise
            except pocket.Blocked as e:
                # Refreshing an old preview cannot make this build item invertible.
                if revision is not None and e.code != "invalid_transform":
                    raise SessionError("stale_preview") from None
                raise SessionError("pocket_blocked", "pocket %d: %s" % (n + 1, e.code)) from None
            if revision is not None and revision != _revision(p):
                raise SessionError("stale_preview")
            block = self._cut_block(job, entry, p, a, earlier, remove)
            if block:
                raise SessionError("pocket_blocked", "pocket %d: %s" % (n + 1, block))
            planned.append((entry, p))
            earlier.append((a, p))
        pockets = [p for _, p in planned]
        kept = self._kept_pauses(job, set(remove))   # first: a kept pocket that blocks is the reason to give
        pausing = pockets + [k for k, _ in kept.values()]
        copies = [job.copies(e.obj.id) for e, _ in planned] + [n for _, n in kept.values()]
        pauses, pause_warnings = pocket.pauses(pausing, self._user_layers(job), copies)
        if not many and not remove and not (kept and self._changed(job, pauses)):
            raise SessionError("bad_request", "nothing to apply")
        items = pocket.pause_items(pausing, copies)
        adds = [threemf.Addition(e.obj.id, e.item.index, _part_name(p), *p.mesh(), p.transform) for e, p in planned]
        marked = [(a, p) for a, (_, p) in zip(many, planned) if isinstance(a, dict) and a.get("fridge") is True]
        hold = {w for ws in self._fridge_warnings(job, marked, cfg) for w in ws}   # before the write: a bad override must leave no copy
        # Compute everything that can fail before publishing the copy.
        schedule = [self._pause(job, p, n) for p, n in zip(pausing, copies)]
        suppressed = sorted({(r["target_z"], r["suppressed"]) for r in schedule if r["suppressed"]})
        effective = {r["pause_z"] for r in schedule if r["pause_z"] is not None}
        placements = self._placements(job, earlier, remove)
        warnings = {w for p in pockets for w in p.warnings} | hold | {reason for _, reason in suppressed} | {w[0] for w in pause_warnings}
        if self._near(placements):
            warnings.add("nfc_near_magnet")
        result = {"pockets": len(pockets), "removed": len(remove), "pruned": 0,
                  "placements": [x.describe(job) for x in placements],
                  "suppressed": [{"target_z": z, "reason": reason} for z, reason in suppressed],
                  "pauses": [{"top_z": z, "extra": x, "items": items.get(round(z, 6), [])} for z, x in pauses if z in effective]}
        out, ids, cleanup_failed, digest = self._write(job, adds, remove, pauses)
        if cleanup_failed:
            warnings.add("cleanup_failed")
        for x, data in zip(placements, result["placements"]):
            if x.row is not None:
                data["id"] = ids[x.row]
        result.update(path=out, name=os.path.basename(out))
        with self.lock:
            self.written.add(out)
            if self.job is not None and self.job.id == job.id:
                self.job = replace(self.job, applied=True)
        try:
            if not _note_owner(out, digest):
                warnings.add("cleanup_failed")
            result["pruned"] = self._prune(warnings)
        except Exception:   # housekeeping must never hide an already published copy
            warnings.add("cleanup_failed")
        return {**result, "warnings": sorted(warnings)}

    # -------------------------------------------------------------- applied copies

    def _old_copies(self, *, verify=True):
        """Newest first. For automatic pruning, defer hashing until a file is actually due for removal."""
        found, names = [], set(os.listdir(self.storage))
        for name in names:
            m, path = COPY_RE.match(name), os.path.join(self.storage, name)
            base, sep, pid = name.rpartition(READER_SUFFIX)   # a project may be called "nfc.reader-case": not a lease
            if name.endswith(OWNER_SUFFIX) and COPY_RE.fullmatch(name[:-len(OWNER_SUFFIX)]) and name[:-len(OWNER_SUFFIX)] not in names \
                    or sep and COPY_RE.fullmatch(base) and pid.isdigit() and base not in names:
                _forget(path)   # its copy was deleted by hand
            body, tail = name[:-threemf.TMP_SUFFIX_LEN], name[-threemf.TMP_SUFFIX_LEN:]
            if TMP_RE.fullmatch(tail) and COPY_RE.fullmatch(body) and _stale(path):   # a write cut short by a crash
                try:
                    if stat.S_ISREG(os.lstat(path).st_mode):
                        _forget(path)
                except OSError:
                    pass
            if m:
                try:
                    st = os.lstat(path)   # one look: another window may delete it at any moment
                except OSError:
                    continue
                if stat.S_ISREG(st.st_mode):   # a file, not a folder or a link
                    found.append((path, m.group(1), st))
        found.sort(key=lambda c: (c[2].st_mtime_ns, c[0]), reverse=True)
        with self.lock:
            written, reading = set(self.written), self.reading
        if reading:
            _renew(reading)
        seen, old, review = set(), [], []
        for path, project, st in found:
            copy = Copy.verified(path, st)
            if not copy:
                review.append(os.path.basename(path))
            if project not in seen:
                seen.add(project)
            elif copy and path not in written and path != reading and not _read(path, names) and _free(copy):
                if verify and not copy.unchanged():
                    review.append(os.path.basename(path))
                else:
                    old.append(copy)
        return old, len(found) - len(old), review

    def _delete(self, copies):
        """(removed, bytes freed, failed) for deleting these copies."""
        removed = freed = failed = 0
        for copy in copies:
            path = copy.path
            try:
                # A save, replacement or reader can arrive even after the final listing.
                if not _free(copy) or not copy.unchanged() or _read(path, os.listdir(self.storage)):
                    continue
                with self.lock:
                    if path in self.written or path == self.reading or Copy.verified(path, os.lstat(path)) != copy:
                        continue
                    os.remove(path)
            except FileNotFoundError:
                continue
            except OSError:
                failed += 1
                continue
            _forget(path + OWNER_SUFFIX)
            removed, freed = removed + 1, freed + copy.size
        return removed, freed, failed

    def _prune(self, warnings=None):
        """After an apply: drop old copies past KEEP_COPIES or KEEP_DAYS. Best effort: a copy that can't be deleted
        now is tried again after the next apply. Returns how many went."""
        try:
            old, _, _ = self._old_copies(verify=False)
        except OSError:
            if warnings is not None:
                warnings.add("cleanup_failed")
            return 0
        cutoff = time.time() - KEEP_DAYS * 86400
        removed, _, failed = self._delete([c for n, c in enumerate(old) if n >= KEEP_COPIES or c.written < cutoff * 1e9])
        if failed and warnings is not None:
            warnings.add("cleanup_failed")
        return removed

    def copies_status(self):
        old, kept, review = self._old_copies()
        status = {"count": len(old), "bytes": sum(c.size for c in old), "kept": kept}
        if review:
            status["review"] = review
        with self.lock:
            self.confirmation = None
            if old:
                status["confirmation"] = uuid.uuid4().hex
                self.confirmation = (status["confirmation"], set(old))
        return status

    def clear_copies(self, confirmation):
        """Clear only the confirmed snapshot, once. Re-list to protect a newly promoted newest sibling."""
        with self.lock:
            if not self.confirmation or confirmation != self.confirmation[0]:
                raise SessionError("bad_request", "check the list of copies again")
            _, confirmed = self.confirmation
            self.confirmation = None
        removed, freed, failed = self._delete([c for c in self._old_copies(verify=False)[0] if c in confirmed])
        return {"removed": removed, "freed": freed, "failed": failed, **self.copies_status()}


def _file_digest(path):
    """Read one regular file in bounded chunks. An unreadable or replaced file is never eligible."""
    def open_file(name, flags):
        return os.open(name, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))

    try:
        with open(path, "rb", opener=open_file) as stream:
            st = os.fstat(stream.fileno())
            if stat.S_ISREG(st.st_mode) and os.path.samestat(st, os.lstat(path)):
                return hashlib.file_digest(stream, "sha256").hexdigest()
    except OSError:
        pass
    return None


def _note_owner(copy, digest=None):
    """Record the private ZIP's hash. A missing note always protects the published copy."""
    if not digest:
        return False
    try:
        written = os.lstat(copy).st_mtime_ns
        with open(copy + OWNER_SUFFIX, "x", encoding="ascii") as f:
            f.write("%d %d %s" % (os.getpid(), written, digest))
        return True
    except OSError:
        return False


def _note(copy, changed_ns=None):
    """Return (pid, mtime_ns, sha256). Older notes lack the digest and cannot authorize removal."""
    try:
        note = os.lstat(copy + OWNER_SUFFIX)
        if not stat.S_ISREG(note.st_mode) or note.st_size > 128:
            return None, None, None
        if os.name == "posix" and changed_ns is not None and changed_ns > note.st_mtime_ns:
            return None, None, None
        with open(copy + OWNER_SUFFIX, encoding="ascii") as f:
            match = re.fullmatch(r"([1-9][0-9]{0,9})(?: ([0-9]{1,20})(?: ([0-9a-f]{64}))?)?\s?", f.read(129))
    except (OSError, UnicodeError):
        return None, None, None
    if not match or int(match[1]) > 2**31 - 1:
        return None, None, None
    return int(match[1]), int(match[2]) if match[2] else None, match[3]


def _part_name(p):
    """Embedder <label>[ (N up)] (<mode>): read back by threemf.PART_NAME_RE when the copy is applied again."""
    return "Embedder %s%s (%s)" % (p.insert.part_label(), " (%s up)" % p.polarity if p.polarity else "", p.mode)


def _lease(copy):
    return copy + READER_SUFFIX + str(os.getpid())


def _renew(copy):
    """Best effort: take or renew this process's lease on a copy it loaded (not on one deleted by hand since)."""
    if not os.path.isfile(copy):
        return
    try:
        with open(_lease(copy), "a", encoding="utf-8"):
            pass
        os.utime(_lease(copy))
    except OSError:
        pass


def _read(copy, names):
    """Whether another OrcaSlicer still reads the copy: a lease of a running process renewed within STALE_JOB_DAYS.
    A lease of an ended process lapses and goes."""
    prefix = os.path.basename(copy) + READER_SUFFIX
    for name in names:
        if not name.startswith(prefix):
            continue
        try:
            pid = int(name[len(prefix):])
        except ValueError:
            continue
        note = os.path.join(os.path.dirname(copy), name)
        if pid == os.getpid() or pid > 2**31 - 1 or pid > 0 and pid_alive(pid) and not _stale(note):
            return True
        _forget(note)
    return False


def _owner(copy):
    pid = _note(copy)[0]
    return pid if pid else None   # 0: os.kill(0) would signal our own process group


def _forget(note):
    try:
        os.remove(note)
    except OSError:
        pass


_KERNEL32 = None


def _kernel32():
    """kernel32 with its own last error kept per call (use_last_error) and the 64-bit HANDLE OpenProcess returns."""
    global _KERNEL32
    if _KERNEL32 is None:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype = ctypes.c_void_p
        k.OpenProcess.argtypes = (ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong)
        k.GetExitCodeProcess.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong))
        k.CloseHandle.argtypes = (ctypes.c_void_p,)
        _KERNEL32 = k
    return _KERNEL32


def _alive_nt(pid, kernel32=None, last_error=None):
    """Windows: OpenProcess + GetExitCodeProcess. Access denied means it exists; anything unsure means alive."""
    k = kernel32 or _kernel32()
    handle = k.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return (last_error or ctypes.get_last_error)() != 87   # ERROR_INVALID_PARAMETER: no such process
    try:
        code = ctypes.c_ulong()
        if not k.GetExitCodeProcess(handle, ctypes.byref(code)):
            return True   # the code could not be read: keep the copy
        return code.value == 259                 # STILL_ACTIVE
    finally:
        k.CloseHandle(handle)


def pid_alive(pid):
    """Whether process `pid` runs. Unsure is alive: a copy is then kept, never deleted under an open window.
    ponytail: no start-time check against pid reuse (reading it needs a process query OrcaSlicer audits on POSIX);
    a reused pid only keeps a copy, at most STALE_JOB_DAYS."""
    if os.name == "nt":
        return _alive_nt(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:   # PermissionError: another user's process, so it runs
        return True
    return True


def _free(copy):
    """A copy that is not this process's may go: its writer ended, or a week passed."""
    owner = copy.owner
    if owner == os.getpid():
        return False
    if owner is not None and not pid_alive(owner):
        return True
    return time.time() - copy.written / 1e9 > STALE_JOB_DAYS * 86400


def _stale(folder):
    try:
        return time.time() - os.stat(folder).st_mtime > STALE_JOB_DAYS * 86400
    except OSError:
        return False


def _round(v):
    return None if v is None else round(v, 6)


def _describe_pocket(p):
    verts, tris = p.world_mesh()
    return {"mode": p.mode, "face": p.face, "shape": p.shape, "size": [round(v, 6) for v in p.size],
            "outer": [round(v, 6) for v in p.outer()], "depth": _round(p.depth),
            "transform": [round(v, 9) for v in p.transform], "floor": _round(p.floor), "top": _round(p.top),
            "cover": _round(p.cover), "label": p.insert.label, "kind": p.insert.kind, "insert": p.insert.as_dict(),
            **({"polarity": p.polarity} if p.polarity else {}),
            "preview": {"positions": [round(c, 4) for v in verts for c in v], "indices": [i for t in tris for i in t]}}
