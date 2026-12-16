"""Read an Orca/Bambu 3MF project (objects, parts, transforms, plates, settings, pauses) and write a copy with
Embedder's negative parts and pauses. XML is edited as text so everything else stays byte for byte; zip entries
that are not edited are copied as they are. Nothing is extracted to disk. Free of `orca`."""

import json
import math
import os
import re
import shutil
import urllib.parse
import uuid
import xml.etree.ElementTree as ET
from xml.parsers import expat
import zipfile
import zlib
from array import array
from collections import Counter
from dataclasses import dataclass, field
from xml.sax.saxutils import quoteattr

import geometry
import presets

CORE_URI = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
PROD_URI = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
CORE, PROD = "{%s}" % CORE_URI, "{%s}" % PROD_URI
UNIT = "millimeter"
PLATE_GAP = 0.2            # Orca lays plates out at 1.2x the bed size (LOGICAL_PART_PLATE_GAP)
SETTINGS = "Metadata/model_settings.config"
PROJECT = "Metadata/project_settings.config"
GCODES = "Metadata/custom_gcode_per_layer.xml"
PROFILE = "Metadata/layer_heights_profile.txt"
RANGES = "Metadata/layer_config_ranges.xml"
CUT = "Metadata/cut_information.xml"
PART_PREFIX = "Embedder "
PAUSE_PREFIX = "Embedder:"
# Embedder <label>[ (<N|S> up)] (<mode>): the polarity of a magnet rides in the name, which OrcaSlicer keeps
PART_NAME_RE = re.compile(r"^Embedder (.+?)(?: \(([NS]) up\))? \((embedded|open)\)$")


class ThreeMFError(ValueError):
    """A project this module cannot read or edit safely; `code` is stable for the page."""

    def __init__(self, code, detail=""):
        super().__init__(detail or code)
        self.code, self.detail = code, detail


@dataclass(frozen=True)
class MeshData:
    positions: array      # float32 x y z ..., object-local
    indices: array        # uint32 v1 v2 v3 ...
    bbox: tuple = ()      # (min x, min y, min z, max x, max y, max z); () for an empty mesh


@dataclass(frozen=True)
class Part:
    id: str               # component objectid (= model_settings part id)
    name: str
    subtype: str
    matrix: tuple         # part -> object
    file: str             # model file holding the mesh
    extruder: str = ""


@dataclass(frozen=True)
class ModelObject:
    id: str
    name: str
    index: int            # 1-based model object index (layer ranges, cut info)
    parts: tuple
    extruder: str
    uses_path: bool       # components carry p:path
    plain: bool = False   # a bare mesh object without components
    layer_height: str = ""
    raft_layers: str = ""   # a per-object raft (OrcaSlicer: Objects > Support), over the project's


@dataclass(frozen=True)
class Item:
    index: int
    object_id: str
    transform: tuple
    printable: bool
    plate: int = None

    def inverse_transform(self):
        """Build to object frame. A flattened item can still be read and have parts removed."""
        try:
            return geometry.inverse(self.transform)
        except ValueError:
            return None


@dataclass(frozen=True)
class Layer:
    plate: int
    top_z: float
    type: str
    extra: str
    gcode: str
    embedder: bool


@dataclass(frozen=True)
class EmbedderPart:
    id: str
    object_id: str
    name: str
    label: str
    mode: str
    insert: object
    polarity: str = None


@dataclass(frozen=True)
class Addition:
    """A new negative part: mesh in its local frame and the local -> plate frame transform."""
    object_id: str
    item: int             # the build item (instance) the transform was planned on
    name: str
    verts: tuple
    tris: tuple
    transform: tuple


@dataclass(frozen=True)
class Package:
    path: str
    main_name: str
    objects: dict
    items: tuple
    meshes: dict          # (file, object id) -> MeshData
    project: dict
    fallback: dict
    plate_count: int
    plate_meta: dict      # plate -> {key: value} from model_settings
    listed: dict          # (object id, instance number) -> plate, from model_settings <model_instance>
    references: Counter   # (model file, mesh id) -> component and direct build references
    layers: tuple
    profile: bool         # a variable layer height profile is present
    ranges: frozenset     # model object indexes with a layer_height range
    cut: frozenset        # model object indexes with cut connectors
    bed: tuple = None     # ((min x, min y), (max x, max y)) of the printable area
    has_settings: bool = True   # model_settings.config is present (part names and subtypes live there)
    config_source: str = field(default="project")

    def setting(self, key):
        value = self.project[key] if key in self.project else self.fallback.get(key)
        if isinstance(value, list):
            value = value[0] if value else None
        return value

    def plate_origin(self, plate):
        if plate <= 1:
            return (0.0, 0.0)
        if self.bed is None:   # every plate at the origin would put plate 2+ objects in the wrong place
            raise ThreeMFError("no_bed", "the printable area is unknown; plates cannot be told apart")
        cols = max(1, math.ceil(math.sqrt(self.plate_count)))
        row, col = divmod(plate - 1, cols)
        (x0, y0), (x1, y1) = self.bed
        return (round(col * (x1 - x0) * (1 + PLATE_GAP), 6), round(-row * (y1 - y0) * (1 + PLATE_GAP), 6))

    def to_plate(self, item):
        """Object frame -> plate frame for a build item."""
        ox, oy = self.plate_origin(item.plate or 1)
        return geometry.mul(geometry.translation(-ox, -oy, 0), item.transform)

    def item(self, index):
        """The build item with this position in <build> (Item.index)."""
        for it in self.items:
            if it.index == index:
                return it
        raise ThreeMFError("bad_item", "no build item %s" % index)

    def plate_mesh(self, item, part):
        """Plate-frame float32 positions and uint32 indices, wound outward (flipped when mirrored)."""
        m = geometry.mul(self.to_plate(item), part.matrix)
        mesh = self.meshes[(part.file, part.id)]
        src = mesh.positions
        xs, ys, zs = src[0::3], src[1::3], src[2::3]
        pos = array("f", bytes(4 * len(src)))
        for row in range(3):
            a, b, c, d = m[row * 4:row * 4 + 4]
            pos[row::3] = array("f", [a * x + b * y + c * z + d for x, y, z in zip(xs, ys, zs)])
        idx = array("I", mesh.indices)
        if geometry.det(m) < 0:
            idx[1::3], idx[2::3] = idx[2::3], idx[1::3]
        return pos, idx

    def embedder_parts(self):
        out = []
        for obj in self.objects.values():
            for p in obj.parts:
                m = PART_NAME_RE.match(p.name)
                if p.subtype == "negative_part" and m:
                    insert = presets.from_part_label(m.group(1))
                    out.append(EmbedderPart(p.id, obj.id, p.name, insert.label, m.group(3), insert, m.group(2)))
        return tuple(out)

    def instances_rigid(self, object_id):
        """A pocket planned on the first instance shows on instance k at m_k * inverse(m_0) in the plate frame: it
        prints the same only when that is a turn about the bed's Z plus a move across the bed."""
        mats = [i.transform for i in self.items if i.object_id == object_id]
        if len(mats) < 2:
            return True
        try:
            first = geometry.inverse(mats[0])
        except ValueError:   # a flattened instance: nothing to compare against
            return False
        rel = [geometry.mul(m, first) for m in mats[1:]]
        return all(geometry.rigid_z(r) and abs(r[11]) < 1e-6 for r in rel)

    def variable_layers(self, object_id):
        return self.profile or self.objects[object_id].index in self.ranges

    def has_cut_connectors(self, object_id):
        return self.objects[object_id].index in self.cut


# ---------------------------------------------------------------- reading

def _text(zf, name):
    return zf.read(name).decode("utf-8")


def _main_name(zf, names):
    rels = _text(zf, "_rels/.rels") if "_rels/.rels" in names else ""
    m = re.search(r'Target="/?([^"]+\.model)"', rels)
    name = m.group(1) if m else "3D/3dmodel.model"
    if name not in names:
        raise ThreeMFError("no_model", "no 3D model in the project")
    return name


def _resolve(path_attr, current, names):
    if not path_attr:
        return current
    name = path_attr.lstrip("/")
    if name not in names and urllib.parse.unquote(name) in names:
        name = urllib.parse.unquote(name)
    if name not in names:
        raise ThreeMFError("missing_model_file", name)
    return name


def _parse_model(zf, name, names):
    """{object id: (mesh or None, ((file, objectid, transform, has_path), ...))}, build items, object ids in order."""
    try:
        with zf.open(name) as f:
            return _walk(ET.iterparse(f, events=("start", "end")), name, names)
    except ET.ParseError as e:
        raise ThreeMFError("bad_xml", "%s: %s" % (name, e)) from None
    except ThreeMFError:
        raise
    except (ValueError, TypeError, OverflowError, AttributeError) as e:   # Overflow: a negative index; Attribute:
        raise ThreeMFError("bad_xml", "%s: %s" % (name, e)) from None          # a vertex or triangle outside a <mesh>


def _walk(events, name, names):
    """Stream one model file: vertices and triangles go straight into arrays and their elements are cleared."""
    objects, items, order = {}, [], []
    cur = verts = tris = comps = None
    parents = []
    for event, elem in events:
        tag = elem.tag
        if event == "start":
            if tag == CORE + "component" and parents[-2:] != [CORE + "object", CORE + "components"]:
                raise ThreeMFError("xml_layout", "component outside object/components")
            parents.append(tag)
        else:
            parents.pop()
        if event == "start":
            if tag == CORE + "model" and elem.get("unit", UNIT) != UNIT:
                raise ThreeMFError("bad_unit", "unit %s is not supported; only millimetre files" % elem.get("unit"))
            if tag == CORE + "object":
                cur, verts, tris, comps = elem.get("id"), None, None, []
            elif tag == CORE + "mesh":
                verts, tris = array("f"), array("I")
        elif tag == CORE + "vertex":
            verts.extend((float(elem.get("x")), float(elem.get("y")), float(elem.get("z"))))
            elem.clear()
        elif tag == CORE + "triangle":
            tris.extend((int(elem.get("v1")), int(elem.get("v2")), int(elem.get("v3"))))
            elem.clear()
        elif tag == CORE + "component":
            path = elem.get(PROD + "path")
            comps.append((_resolve(path, name, names), elem.get("objectid"), geometry.from_3mf(elem.get("transform")),
                          path is not None))
        elif tag == CORE + "object":
            objects[cur] = (_mesh(cur, verts, tris), tuple(comps))
            order.append(cur)
            elem.clear()
        elif tag == CORE + "item":
            items.append((elem.get("objectid"), geometry.from_3mf(elem.get("transform")), elem.get("printable") != "0"))
    return objects, items, order


def _mesh(oid, verts, tris):
    if verts is None:
        return None
    if tris and max(tris) >= len(verts) // 3:
        raise ThreeMFError("bad_mesh", "object %s has a triangle outside its vertices" % oid)
    if not verts:
        return MeshData(verts, tris)
    if not math.isfinite(sum(verts)):   # NaN or infinity anywhere (a float32 past 3.4e38 reads as infinity)
        raise ThreeMFError("bad_mesh", "object %s has a vertex that is not a finite number" % oid)
    axes = [verts[k::3] for k in range(3)]
    return MeshData(verts, tris, tuple(min(a) for a in axes) + tuple(max(a) for a in axes))


def _model_settings(text):
    objects, plates, listed = {}, {}, {}
    if not text:
        return objects, plates, listed
    root = ET.fromstring(text)
    for obj in root.iter("object"):
        meta = {m.get("key"): m.get("value", "") for m in obj.findall("metadata")}
        parts = {}
        for p in obj.findall("part"):
            pm = {m.get("key"): m.get("value", "") for m in p.findall("metadata")}
            parts[p.get("id")] = {"name": pm.get("name", ""), "subtype": p.get("subtype", "normal_part"),
                                  "extruder": pm.get("extruder", "")}
        objects[obj.get("id")] = {"name": meta.get("name", ""), "extruder": meta.get("extruder") or "1",
                                  "layer_height": meta.get("layer_height", ""),
                                  "raft_layers": meta.get("raft_layers", ""), "parts": parts}
    for n, plate in enumerate(root.iter("plate"), 1):
        meta = {m.get("key"): m.get("value", "") for m in plate.findall("metadata")}
        pid = int(meta.get("plater_id") or n)
        plates[pid] = meta
        for mi in plate.findall("model_instance"):
            kv = {m.get("key"): m.get("value", "") for m in mi.findall("metadata")}
            if kv.get("object_id") and (kv.get("instance_id") or "0").isdigit():
                listed.setdefault((kv["object_id"], int(kv.get("instance_id") or 0)), pid)
    return objects, plates, listed


def _objects(models, main, order, items, meta):
    """Top-level objects referenced by the build, with their parts resolved through components."""
    referenced = {oid for oid, _, _ in items}
    out = {}
    for oid in [o for o in order if o in referenced]:
        mesh, comps = models[main][0][oid]
        info = meta.get(oid, {"name": "", "extruder": "1", "layer_height": "", "raft_layers": "", "parts": {}})
        if mesh is not None:
            parts = (Part(oid, info["name"], "normal_part", geometry.IDENTITY, main),)
        else:
            parts = tuple(_part(models, file, cid, t, info) for file, cid, t, _ in comps)
        out[oid] = ModelObject(oid, info["name"] or "object %s" % oid, len(out) + 1, parts, info["extruder"],
                               any(c[3] for c in comps), mesh is not None, info["layer_height"], info["raft_layers"])
    return out


def _part(models, file, cid, transform, info):
    target = models[file][0].get(cid)
    if target is None or target[0] is None:
        raise ThreeMFError("nested_components", "component %s is not a mesh" % cid)
    p = info["parts"].get(cid, {})
    return Part(cid, p.get("name", ""), p.get("subtype", "normal_part"), transform, file, p.get("extruder", ""))


def _our_pause(attrs):
    return "top_z" in attrs and attrs.get("type") == "1" and not attrs.get("gcode") and attrs.get("extra", "").startswith(PAUSE_PREFIX)


def _layers(text):
    if not text:
        return ()
    out = []
    for plate in ET.fromstring(text).iter("plate"):
        info = plate.find("plate_info")
        pid = int(info.get("id")) if info is not None else 1
        for layer in plate.iter("layer"):
            if layer.get("top_z") is None:
                continue
            extra = layer.get("extra", "")
            out.append(Layer(pid, float(layer.get("top_z")), layer.get("type", ""), extra, layer.get("gcode", ""),
                             _our_pause(layer.attrib)))
    return tuple(out)


def _indexes(text, child_test):
    if not text:
        return frozenset()
    return frozenset(int(o.get("id")) for o in ET.fromstring(text).iter("object") if child_test(o))


def _has_layer_range(obj):
    return any(opt.get("opt_key") == "layer_height" for opt in obj.iter("option"))


def _has_connectors(obj):
    cut_id = obj.find("cut_id")
    return obj.find("connectors") is not None or (cut_id is not None and int(cut_id.get("connectors_cnt", "0")) > 0)


def _bed(value):
    if isinstance(value, str):
        value = value.split(",")
    try:
        pts = [tuple(float(c) for c in str(p).split("x")) for p in value or []]
    except ValueError:
        return None
    if len(pts) < 3 or any(len(p) < 2 for p in pts):   # "200" has no y
        return None
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys)), (max(xs), max(ys))


def _project(zf, names):
    if PROJECT not in names:
        return {}
    try:
        data = json.loads(_text(zf, PROJECT) or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def read(path, fallback=None):
    """Parse a project. `fallback`: preset values used when the project does not carry a setting."""
    if not os.path.isfile(path):
        raise ThreeMFError("not_found", str(path))
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        raise ThreeMFError("bad_package", str(e)) from None
    with zf:
        try:
            return _read(zf, path, dict(fallback or {}))
        except ThreeMFError:
            raise
        except (ET.ParseError, KeyError, zipfile.BadZipFile, ValueError, TypeError, EOFError, zlib.error) as e:
            raise ThreeMFError("bad_package", "%s: %s" % (type(e).__name__, e)) from None


def _read(zf, path, fallback):
    names = set(zf.namelist())
    main = _main_name(zf, names)
    models = {main: _parse_model(zf, main, names)}
    for _, comps in list(models[main][0].values()):
        for file, _, _, _ in comps:
            if file not in models:
                models[file] = _parse_model(zf, file, names)
    meta, plate_meta, listed = _model_settings(_text(zf, SETTINGS) if SETTINGS in names else "")
    raw_items = models[main][1]
    objects = _objects(models, main, models[main][2], raw_items, meta)
    meshes = {(file, oid): mesh for file, (objs, _, _) in models.items() for oid, (mesh, _) in objs.items() if mesh is not None}
    # A mesh can also be used by a different object, even one outside the current build.
    references = Counter((file, cid) for objs, _, _ in models.values() for _, components in objs.values()
                         for file, cid, _, _ in components)
    references.update((file, oid) for file, (_, items, _) in models.items() for oid, _, _ in items)
    project = _project(zf, names)
    pkg = Package(path=str(path), main_name=main, objects=objects,
                  items=tuple(Item(i, oid, t, printable) for i, (oid, t, printable) in enumerate(raw_items) if oid in objects),
                  meshes=meshes, references=references, project=project, fallback=fallback, plate_count=max(1, len(plate_meta)),
                  plate_meta=plate_meta, listed=listed, layers=_layers(_text(zf, GCODES) if GCODES in names else ""),
                  profile=PROFILE in names and bool(_text(zf, PROFILE).strip()),
                  ranges=_indexes(_text(zf, RANGES) if RANGES in names else "", _has_layer_range),
                  cut=_indexes(_text(zf, CUT) if CUT in names else "", _has_connectors),
                  config_source="project" if project else "preset", has_settings=SETTINGS in names)
    pkg = Package(**{**pkg.__dict__, "bed": _bed(project.get("printable_area", fallback.get("printable_area")))})
    seen, items = {}, []
    for it in pkg.items:
        n = seen.get(it.object_id, 0)
        seen[it.object_id] = n + 1
        plate = pkg.listed.get((it.object_id, n)) or _plate_of(pkg, it)
        items.append(Item(it.index, it.object_id, it.transform, it.printable, plate))
    return Package(**{**pkg.__dict__, "items": tuple(items)})


def _plate_of(pkg, item):
    """Fallback when model_settings does not list the instance: the first plate whose area the item's bounding
    box touches (Orca: PartPlateList::reload_all_objects), from the parts' cached boxes."""
    if pkg.plate_count == 1 and pkg.bed is None:
        return 1
    if pkg.bed is None:
        raise ThreeMFError("no_bed", "the printable area is unknown; plates cannot be told apart")
    xs, ys = [], []
    for part in pkg.objects[item.object_id].parts:
        box = pkg.meshes[(part.file, part.id)].bbox
        if part.subtype != "normal_part" or not box:
            continue
        m = geometry.mul(item.transform, part.matrix)
        for corner in ((x, y, z) for x in (box[0], box[3]) for y in (box[1], box[4]) for z in (box[2], box[5])):
            x, y, _ = geometry.apply(m, corner)
            xs.append(x)
            ys.append(y)
    if not xs:
        return None
    (bx0, by0), (bx1, by1) = pkg.bed
    for plate in range(1, pkg.plate_count + 1):
        ox, oy = Package.plate_origin(pkg, plate)
        if min(xs) <= ox + bx1 and max(xs) >= ox + bx0 and min(ys) <= oy + by1 and max(ys) >= oy + by0:
            return plate
    return None


# ---------------------------------------------------------------- writing

@dataclass
class _Element:
    tag: str
    attrs: dict
    start: int
    close: int = None
    end: int = None
    children: list = field(default_factory=list)
    content: bool = False

    def all(self, tag):
        return [c for c in self.children if c.tag == tag]

    def one(self, tag, **attrs):
        found = [c for c in self.all(tag) if all(c.attrs.get(k) == v for k, v in attrs.items())]
        if len(found) != 1:
            raise ThreeMFError("xml_layout", "expected one %s under %s" % (tag, self.tag))
        return found[0]


class _Xml:
    """Expat gives byte offsets, including for paired elements and quoted '>'. Keep original bytes outside edits.
    Only the shallow structure is needed. Never build a second tree of vertices and triangles."""
    def __init__(self, data):
        self.data, self.edits, self.max_id = data, [], 0
        parser = expat.ParserCreate("UTF-8")
        stack = [_Element("", {}, 0)]

        def content(*_):
            if stack[-1] is not None:
                stack[-1].content = True

        def start(tag, attrs):
            if len(stack) == 1 and tag == "custom_gcodes_per_layer":
                parser.CharacterDataHandler = lambda value: content() if value.strip() else None
                parser.CommentHandler = parser.ProcessingInstructionHandler = content
            if tag in ("layer", "plate") and len(stack) > 1 and stack[1].tag == "custom_gcodes_per_layer":
                if tag == "plate" and len(stack) != 2 or tag == "layer" and (len(stack) != 3 or stack[2].tag != "plate"):
                    raise ThreeMFError("xml_layout", "expected layer under plate")
            if len(stack) > 5:
                stack.append(None)
                return
            for key in ("id", "objectid"):
                value = attrs.get(key, "")
                if value.isdecimal() and len(value) < 20:
                    self.max_id = max(self.max_id, int(value))
            node = _Element(tag, attrs, parser.CurrentByteIndex)
            stack[-1].children.append(node)
            stack.append(node)

        def end(tag):
            node = stack.pop()
            if node is None:
                return
            at = parser.CurrentByteIndex
            if not node.children and data[at-2:at] == b"/>" and not data.startswith(b"</" + tag.encode() + b">", at):
                node.end = at
            else:
                node.close = at
                node.end = data.index(b">", at) + 1

        def unsupported(*_):
            raise ThreeMFError("xml_layout", "document types cannot be edited")

        parser.StartDoctypeDeclHandler = unsupported
        parser.StartElementHandler, parser.EndElementHandler = start, end
        try:
            parser.Parse(data, True)
        except expat.ExpatError as exc:
            raise ThreeMFError("xml_layout", str(exc)) from None
        self.root = stack[0].children[0]
        self.prod = next((k[6:] for k, v in self.root.attrs.items() if k.startswith("xmlns:") and v == PROD_URI), None)

    def line_start(self, at):
        line = self.data.rfind(b"\n", 0, at) + 1
        return at if self.data[line:at].strip() else line

    def before(self, at, block):
        if at is None:
            raise ThreeMFError("xml_layout", "expected a closing tag")
        at = self.line_start(at)
        self.edits.append((at, at, block.encode("utf-8")))

    def remove(self, node):
        end = node.end + int(self.data[node.end:node.end+1] == b"\n")
        self.edits.append((self.line_start(node.start), end, b""))

    def result(self):
        parts, last = [], 0
        for start, end, replacement in sorted(self.edits, key=lambda e: e[:2]):
            if start < last:
                raise ThreeMFError("xml_layout", "overlapping XML edits")
            parts.extend((self.data[last:start], replacement))
            last = end
        return b"".join([*parts, self.data[last:]])


def _mesh_object(oid, verts, tris, prod):
    uid = ' %s:UUID="%s"' % (prod, uuid.uuid4()) if prod else ""
    v = "".join('     <vertex x="%s" y="%s" z="%s"/>\n' % tuple(geometry.fmt(c) for c in p) for p in verts)
    t = "".join('     <triangle v1="%d" v2="%d" v3="%d"/>\n' % tri for tri in tris)
    return ('  <object id="%s"%s type="other">\n   <mesh>\n    <vertices>\n%s    </vertices>\n    <triangles>\n%s'
            '    </triangles>\n   </mesh>\n  </object>\n' % (oid, uid, v, t))


def _part_xml(oid, name, matrix, extruder, faces):
    return ('    <part id="%s" subtype="negative_part">\n      <metadata key="name" value=%s/>\n'
            '      <metadata key="matrix" value="%s"/>\n      <metadata key="extruder" value=%s/>\n'
            '      <mesh_stat face_count="%d" edges_fixed="0" degenerate_facets="0" facets_removed="0" facets_reversed="0" backwards_edges="0"/>\n'
            '    </part>\n' % (oid, quoteattr(name), geometry.to_config(matrix), quoteattr(extruder), faces))


def _component_matrix(pkg, add):
    """Object frame transform of the new part: inverse(item) x pocket world, made right-handed."""
    item = pkg.item(add.item)
    inverse = item.inverse_transform()
    if inverse is None:
        raise ThreeMFError("invalid_transform")
    world = geometry.mul(geometry.translation(*pkg.plate_origin(item.plate or 1), 0), add.transform)
    m = geometry.mul(inverse, world)
    return geometry.mul(m, geometry.scale(-1, 1, 1)) if geometry.det(m) < 0 else m


def _remove_part(pkg, docs, references, oid, pid):
    """Remove only the named object's component, matching mesh and settings part."""
    owner = pkg.objects.get(oid)
    if owner is None or (pid, oid) not in {(e.id, e.object_id) for e in pkg.embedder_parts()}:
        raise ThreeMFError("not_embedder_part", "part %s of object %s is not an Embedder pocket" % (pid, oid))
    if pkg.has_cut_connectors(oid):
        raise ThreeMFError("cut_object", owner.name)
    part = next(p for p in owner.parts if p.id == pid)
    main, mesh, cfg = docs[pkg.main_name], docs[part.file], docs[SETTINGS]
    components = main.root.one("resources").one("object", id=oid).one("components")
    main.remove(components.one("component", objectid=pid))
    references[part.file, pid] -= 1
    if not references[part.file, pid]:
        mesh.remove(mesh.root.one("resources").one("object", id=pid))
    cfg.remove(cfg.root.one("object", id=oid).one("part", id=pid))


def _component_tag(main, first, external, new_id, matrix):
    """Copy the path attribute as written, from a surviving sibling."""
    attrs = ""
    if external:
        raw = main.data[first.start:first.end].decode("utf-8")
        key = "%s:path" % main.prod
        attributes = re.finditer(r"""\s+(([\w.:-]+)\s*=\s*(?:"[^"]*"|'[^']*'))""", raw)
        path = next((m[1] for m in attributes if m[2] == key), None)
        if not path or not first.attrs.get(key):
            raise ThreeMFError("xml_layout", "component path is not in the production namespace")
        attrs = " " + path
    prod = main.prod
    uid = ' %s:UUID="%s"' % (prod, uuid.uuid4()) if prod else ""
    return '    <component%s objectid="%s"%s transform="%s"/>\n' % (attrs, new_id, uid, geometry.to_3mf(matrix))


def _add_part(pkg, docs, add, new_id, removed=()):
    obj = pkg.objects.get(add.object_id)
    if obj is None or obj.plain:
        raise ThreeMFError("unsupported_object", obj.name if obj else str(add.object_id))   # the detail is the name
    if pkg.has_cut_connectors(obj.id):
        raise ThreeMFError("cut_object", obj.name)
    matrix = _component_matrix(pkg, add)
    # the part whose file and p:path the new one copies: one that stays (a removed one has no <component> left)
    ref = next((p for p in obj.parts if p.id not in removed and p.subtype == "normal_part"),
               next((p for p in obj.parts if p.id not in removed), obj.parts[0]))
    main, target, cfg = docs[pkg.main_name], docs[ref.file], docs[SETTINGS]
    parent = main.root.one("resources").one("object", id=obj.id)
    components = parent.one("components")
    first = components.one("component", objectid=ref.id)
    tag = _component_tag(main, first, target is not main, new_id, matrix)
    mesh = _mesh_object(new_id, add.verts, add.tris, target.prod)
    # Inline meshes must be defined before the object that references them.
    target.before(parent.start if target is main else target.root.one("resources").close, mesh)
    main.before(components.close, tag)
    cfg.before(cfg.root.one("object", id=obj.id).close,
               _part_xml(new_id, add.name, matrix, obj.extruder, len(add.tris)))


def _layer_tag(z, extra):
    return '<layer top_z="%s" type="1" extruder="1" color="" extra=%s gcode=""/>' % (geometry.fmt(z), quoteattr(extra))


def mode_tag(filaments):
    """The mode a new plate block gets: one filament prints as SingleExtruder, otherwise MultiExtruder."""
    return '<mode value="%s"/>' % ("SingleExtruder" if filaments == 1 else "MultiExtruder")


def gcode_xml(text, plate, pauses, new_mode='<mode value="MultiExtruder"/>'):
    """Replace only our pauses. Preserve original layer bytes, plate metadata and unrelated children."""
    if not text:
        if not pauses:
            return None
        text = '<?xml version="1.0" encoding="utf-8"?>\n<custom_gcodes_per_layer>\n</custom_gcodes_per_layer>\n'
    doc = _Xml(text.encode("utf-8"))
    root = doc.root
    if root.tag != "custom_gcodes_per_layer":
        raise ThreeMFError("xml_layout", "custom_gcode_per_layer.xml has no root")
    blocks = {}
    for block in root.all("plate"):
        info = block.all("plate_info")
        pid = info[0].attrs.get("id", "").strip() if info else "1"
        if len(info) > 1 or not pid.isdecimal() or len(pid) > 10 or int(pid) in blocks:
            raise ThreeMFError("xml_layout", "ambiguous custom G-code plate")
        blocks[int(pid)] = block
    block = blocks.get(plate)
    pending = [(z, _layer_tag(z, extra).encode("utf-8")) for z, extra in pauses]
    if block is None or block.close is None:
        if not pending:
            return text
        body = "".join(t.decode("utf-8") + "\n" for _, t in sorted(pending))
        addition = '<plate>\n<plate_info id="%d"/>\n%s%s\n</plate>\n' % (plate, body, new_mode)
        if block is not None:
            if block.attrs:
                raise ThreeMFError("xml_layout", "unsupported empty plate")
            doc.edits.append((block.start, block.end, addition.encode("utf-8")))
        elif root.close is None:
            doc.edits.append((root.end - 2, root.end, (">\n" + addition + "</custom_gcodes_per_layer>").encode("utf-8")))
        else:
            doc.before(root.close, addition)
        return doc.result().decode("utf-8")
    layers = block.all("layer")
    if not pauses and not any(_our_pause(layer.attrs) for layer in layers):
        return text
    for layer in layers:
        if _our_pause(layer.attrs):
            if layer.children or layer.content:
                raise ThreeMFError("xml_layout", "unexpected content in a pause layer")
            continue
        try:
            height = float(layer.attrs.get("top_z", "-inf"))
        except ValueError:
            height = -math.inf
        pending.append((height, doc.data[layer.start:layer.end]))
    # Only discard an empty plate made up of our ordinary scaffold. Preserve user attributes and text.
    scaffold = {"plate_info": {"id"}, "mode": {"value"}}
    if not pending and not block.attrs and not block.content and all(
            c.tag == "layer" or c.close is None and c.attrs.keys() == scaffold.get(c.tag) for c in block.children):
        doc.remove(block)
    else:
        # Reuse the layer slots in height order. Comments and unknown siblings stay in place.
        tags = [tag for _, tag in sorted(pending, key=lambda item: item[0])]
        for i, layer in enumerate(layers):
            doc.edits.append((layer.start, layer.end, tags[i] if i < len(tags) else b""))
        mode = block.all("mode")
        if len(tags) > len(layers):
            extra = b"\n".join(tags[len(layers):]).decode("utf-8") + "\n"
            doc.before(mode[0].start if mode and (not layers or layers[-1].end <= mode[0].start) else block.close, extra)
        if tags and not mode:
            doc.before(block.close, new_mode + "\n")
    return doc.result().decode("utf-8")


def _filaments(pkg):
    colours = pkg.project.get("filament_colour", pkg.fallback.get("filament_colour"))
    return len(colours) if isinstance(colours, list) else None


def _publish(tmp, out):
    """Move the finished temporary file to `out` without ever replacing an existing file: a hard link fails
    when `out` exists; where links are not supported, an exclusive create does the same job."""
    try:
        os.link(tmp, out)
        return
    except FileExistsError:
        raise ThreeMFError("exists", out) from None
    except OSError:
        pass
    try:
        target = open(out, "xb")
    except FileExistsError:
        raise ThreeMFError("exists", out) from None
    try:
        with target as dst, open(tmp, "rb") as src:
            shutil.copyfileobj(src, dst)
    except BaseException:
        os.remove(out)
        raise


TMP_SUFFIX_LEN = len(".12345678.tmp")


def tmp_name(out):
    """The temporary file write() builds next to `out`; TMP_SUFFIX_LEN is what it adds."""
    return "%s.%s.tmp" % (out, uuid.uuid4().hex[:8])


def write(pkg, out, plate, additions=(), removals=(), pauses=(), *, before_publish=None):
    """Write a new copy and return (added part IDs in request order, temporary cleanup failed)."""
    out = str(out)
    added = []
    if os.path.exists(out):
        raise ThreeMFError("exists", out)
    tmp = tmp_name(out)
    created = cleanup_failed = False
    try:
        with zipfile.ZipFile(pkg.path) as zin:
            names, edits = zin.namelist(), {}
            if additions or removals:
                if not pkg.has_settings:
                    raise ThreeMFError("no_model_settings", "the project has no model_settings.config to mark a part negative")
                models = {pkg.main_name, SETTINGS, *(p.file for o in pkg.objects.values() for p in o.parts)}
                docs = {name: _Xml(zin.read(name)) for name in models}
                references = pkg.references.copy()
                for oid, pid in removals:
                    _remove_part(pkg, docs, references, oid, pid)
                next_id = max(doc.max_id for doc in docs.values()) + 1
                for k, add in enumerate(additions):
                    pid = str(next_id + k)
                    _add_part(pkg, docs, add, pid, {part for oid, part in removals if oid == add.object_id})
                    added.append("%s:%s" % (add.object_id, pid))
                edits = {name: doc.result() for name, doc in docs.items() if doc.edits}
            gcodes = gcode_xml(_text(zin, GCODES) if GCODES in names else "", plate, pauses, mode_tag(_filaments(pkg)))
            if gcodes is not None:
                edits[GCODES] = gcodes.encode("utf-8")
            with zipfile.ZipFile(tmp, "x", zipfile.ZIP_DEFLATED) as zout:
                created = True
                for info in zin.infolist():
                    data = edits[info.filename] if info.filename in edits else zin.read(info)
                    zout.writestr(info, data)
                if GCODES not in names and GCODES in edits:
                    new = zipfile.ZipInfo(GCODES, date_time=zin.getinfo(pkg.main_name).date_time)
                    new.compress_type = zipfile.ZIP_DEFLATED
                    zout.writestr(new, edits[GCODES])
        if before_publish is not None:
            before_publish(tmp)  # the closed ZIP, before another application can save over the result
        _publish(tmp, out)
    finally:
        if created:
            try:
                os.remove(tmp)
            except FileNotFoundError:
                pass
            except OSError:
                cleanup_failed = True  # a published result or the original write error still belongs to the user
    return added, cleanup_failed

