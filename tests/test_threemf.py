import os
import re
import sys
import tempfile
import unittest
import zipfile
from xml.etree import ElementTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "src", "embedder"), os.path.join(ROOT, "tests")]
import fixtures  # noqa: E402
import geometry as g  # noqa: E402
import threemf  # noqa: E402

FALLBACK = {"layer_height": "0.12", "initial_layer_print_height": "0.2", "machine_pause_gcode": "PAUSE"}


def bbox(positions):
    xs, ys, zs = positions[0::3], positions[1::3], positions[2::3]
    return (round(min(xs), 4), round(min(ys), 4), round(min(zs), 4)), (round(max(xs), 4), round(max(ys), 4), round(max(zs), 4))


def signed_volume(pos, idx):
    total = 0.0
    for k in range(0, len(idx), 3):
        a, b, c = (pos[3 * idx[k + i]:3 * idx[k + i] + 3] for i in range(3))
        total += a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0])
    return total / 6


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def make(self, builder, name="src.3mf", **kw):
        return builder(os.path.join(self.tmp, name), **kw)

    def read(self, builder, **kw):
        return threemf.read(self.make(builder, **kw), FALLBACK)


class Read(Base):
    def test_cube_with_sub_model(self):
        pkg = self.read(fixtures.cube)
        self.assertEqual(pkg.main_name, "3D/3dmodel.model")
        (item,) = pkg.items
        self.assertEqual((item.plate, item.object_id), (1, "2"))
        obj = pkg.objects["2"]
        self.assertEqual((obj.name, obj.index, obj.extruder), ("cube", 1, "1"))
        (p,) = obj.parts
        self.assertEqual((p.id, p.subtype, p.file, p.name), ("1", "normal_part", "3D/Objects/object_1.model", "cube"))
        pos, idx = pkg.plate_mesh(item, p)
        self.assertEqual(bbox(pos), ((100, 100, 0), (120, 120, 20)))
        self.assertEqual(len(idx), 36)
        self.assertGreater(signed_volume(pos, idx), 0)
        self.assertEqual(pkg.setting("layer_height"), "0.2")
        self.assertEqual(pkg.config_source, "project")
        self.assertEqual(pkg.plate_count, 1)
        self.assertEqual(pkg.layers, ())

    def test_sub_model_name_with_spaces(self):
        pkg = self.read(fixtures.spaced_submodel)
        self.assertEqual(pkg.objects["2"].parts[0].file, "3D/Objects/OrcaSlicer Badge Logo_47.model")
        self.assertEqual(len(pkg.plate_mesh(pkg.items[0], pkg.objects["2"].parts[0])[1]), 36)

    def test_inline_meshes(self):
        pkg = self.read(fixtures.inline)
        p = pkg.objects["2"].parts[0]
        self.assertEqual(p.file, "3D/3dmodel.model")
        self.assertFalse(pkg.objects["2"].uses_path)
        self.assertEqual(bbox(pkg.plate_mesh(pkg.items[0], p)[0]), ((100, 100, 0), (120, 120, 20)))

    def test_multi_part_with_negative_part(self):
        pkg = self.read(fixtures.multipart_with_negative)
        obj = pkg.objects["3"]
        self.assertEqual([(p.name, p.subtype) for p in obj.parts], [("body", "normal_part"), ("hole", "negative_part")])
        self.assertEqual(pkg.embedder_parts(), ())
        lo, hi = bbox(pkg.plate_mesh(pkg.items[0], obj.parts[1])[0])
        self.assertEqual((lo[2], hi[2]), (-1, 11))

    def test_rotated_mirrored_item(self):
        pkg = self.read(fixtures.rotated_mirrored)
        item = pkg.items[0]
        self.assertLess(g.det(item.transform), 0)
        pos, idx = pkg.plate_mesh(item, pkg.objects["2"].parts[0])
        self.assertEqual(bbox(pos), ((100, 60, 0), (120, 80, 20)))
        self.assertGreater(signed_volume(pos, idx), 0, "winding flipped back to outward")

    def test_two_instances_and_rigid_check(self):
        pkg = self.read(fixtures.two_instances)
        self.assertEqual([i.plate for i in pkg.items], [1, 1])
        self.assertTrue(pkg.instances_rigid("2"))
        mirrored = threemf.read(self.make(fixtures.build, name="m.3mf", items=[(0, fixtures.IDENT), (0, "-1 0 0 0 1 0 0 0 1 50 0 0")]))
        self.assertFalse(mirrored.instances_rigid("2"))

    def test_two_plates_by_position(self):
        pkg = self.read(fixtures.two_plates)
        self.assertEqual(pkg.plate_count, 2)
        self.assertEqual([i.plate for i in pkg.items], [1, 2])
        part = pkg.objects["2"].parts[0]
        self.assertEqual(bbox(pkg.plate_mesh(pkg.items[1], part)[0]), bbox(pkg.plate_mesh(pkg.items[0], part)[0]))
        self.assertEqual(pkg.plate_origin(2), (307.2, 0.0))

    def test_plate_membership_comes_from_model_settings_first(self):
        items = [(0, "1 0 0 0 1 0 0 0 1 100 100 0"), (0, "1 0 0 0 1 0 0 0 1 407.2 100 0")]
        pkg = self.read(fixtures.build, items=items, plates=2, plate_items=[[1], [0]])   # lists contradict positions
        self.assertEqual([i.plate for i in pkg.items], [2, 1])
        unlisted = self.read(fixtures.build, name="u.3mf", items=items, plates=2, plate_items=[[], []])
        self.assertEqual([i.plate for i in unlisted.items], [1, 2], "by position when the lists are silent")

    def test_item_lookup_by_index(self):
        pkg = self.read(fixtures.two_instances)
        self.assertIs(pkg.item(1), pkg.items[1])
        with self.assertRaises(threemf.ThreeMFError):
            pkg.item(7)

    def test_layer_without_height_is_skipped(self):
        xml = fixtures.user_pause_xml(5.0).replace("<mode", '<layer type="2" extruder="1" color="" extra="" gcode=""/>\n<mode')
        pkg = self.read(fixtures.build, gcode_xml=xml)
        self.assertEqual([l.top_z for l in pkg.layers], [5.0])

    def test_empty_project_settings_fall_back(self):
        pkg = self.read(fixtures.empty_settings)
        self.assertEqual(pkg.config_source, "preset")
        self.assertEqual(pkg.setting("layer_height"), "0.12")
        self.assertEqual(pkg.setting("machine_pause_gcode"), "PAUSE")
        self.assertIsNone(pkg.setting("raft_layers"))

    def test_list_values_take_the_first(self):
        settings = dict(fixtures.SETTINGS, raft_layers=["2", "0"])
        self.assertEqual(self.read(fixtures.build, settings=settings).setting("raft_layers"), "2")

    def test_existing_user_pause(self):
        pkg = self.read(fixtures.user_pause, z=19.2)
        (layer,) = pkg.layers
        self.assertEqual((layer.plate, layer.top_z, layer.type, layer.extra, layer.embedder), (1, 19.2, "2", "", False))

    def test_variable_layers_and_cut(self):
        ranges = ('<?xml version="1.0" encoding="utf-8"?>\n<objects>\n <object id="1">\n  <range min_z="0" max_z="5">\n'
                  '   <option opt_key="layer_height">0.1</option>\n  </range>\n </object>\n</objects>\n')
        pkg = self.read(fixtures.cube, extra={"Metadata/layer_config_ranges.xml": ranges})
        self.assertTrue(pkg.variable_layers("2"))
        self.assertFalse(self.read(fixtures.cube, name="b.3mf").variable_layers("2"))
        profile = self.read(fixtures.cube, name="c.3mf", extra={"Metadata/layer_heights_profile.txt": "object_id=1|0;0.2;10;0.1\n"})
        self.assertTrue(profile.variable_layers("2"))
        cut = ('<?xml version="1.0" encoding="utf-8"?>\n<objects>\n <object id="1">\n  <cut_id id="5" check_sum="1" connectors_cnt="2"/>\n'
               ' </object>\n</objects>\n')
        self.assertTrue(self.read(fixtures.cube, name="d.3mf", extra={"Metadata/cut_information.xml": cut}).has_cut_connectors("2"))
        self.assertFalse(pkg.has_cut_connectors("2"))

    def test_errors(self):
        path = self.make(fixtures.cube)
        with zipfile.ZipFile(path) as z:
            model = z.read("3D/3dmodel.model").decode()
        bad = os.path.join(self.tmp, "inch.3mf")
        fixtures.build(bad, extra={"3D/3dmodel.model": model.replace('unit="millimeter"', 'unit="inch"')})
        for target, code in ((bad, "bad_unit"), (os.path.join(self.tmp, "none.3mf"), "not_found")):
            with self.assertRaises(threemf.ThreeMFError) as cm:
                threemf.read(target)
            self.assertEqual(cm.exception.code, code)
        broken = os.path.join(self.tmp, "broken.3mf")
        with open(broken, "wb") as f:
            f.write(b"not a zip")
        with self.assertRaises(threemf.ThreeMFError) as cm:
            threemf.read(broken)
        self.assertEqual(cm.exception.code, "bad_package")

    def test_no_model_settings(self):
        src = self.make(fixtures.cube)
        bare = os.path.join(self.tmp, "bare.3mf")
        with zipfile.ZipFile(src) as zin, zipfile.ZipFile(bare, "w") as zout:
            for info in zin.infolist():
                if info.filename != threemf.SETTINGS:
                    zout.writestr(info, zin.read(info))
        pkg = threemf.read(bare, FALLBACK)
        self.assertEqual(len(pkg.items), 1)
        self.assertEqual(pkg.listed, {})

    def test_malformed_values_are_a_bad_package(self):
        bad_z = '<?xml version="1.0"?>\n<custom_gcodes_per_layer><plate><plate_info id="1"/><layer top_z="abc" type="1"/></plate></custom_gcodes_per_layer>'
        bad_plate = '<?xml version="1.0"?>\n<custom_gcodes_per_layer><plate><plate_info/><layer top_z="1" type="1"/></plate></custom_gcodes_per_layer>'
        for n, xml in enumerate((bad_z, bad_plate)):
            path = fixtures.build(os.path.join(self.tmp, "bad%d.3mf" % n), gcode_xml=xml)
            with self.assertRaises(threemf.ThreeMFError) as cm:
                threemf.read(path)
            self.assertEqual(cm.exception.code, "bad_package")

    def test_malformed_meshes_are_bad_xml(self):
        """A negative triangle index or a vertex outside a <mesh> is refused, not an internal error."""
        path = self.make(fixtures.cube)
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.endswith(".model") and "<triangle " in z.read(n).decode()]
            model = z.read(names[0]).decode()
        edits = (re.sub(r'v1="\d+"', 'v1="-1"', model, count=1),
                 model.replace("<mesh>", '<vertex x="0" y="0" z="0"/><mesh>', 1))
        for n, text in enumerate(edits):
            self.assertNotEqual(text, model)
            bad = fixtures.build(os.path.join(self.tmp, "mesh%d.3mf" % n), extra={names[0]: text})
            with self.assertRaises(threemf.ThreeMFError) as cm:
                threemf.read(bad)
            self.assertEqual(cm.exception.code, "bad_xml")

    def test_a_plate_without_plate_info_is_plate_1(self):
        """_layers reads it as plate 1, so the writer replaces it instead of adding a second plate 1 block."""
        xml = '<custom_gcodes_per_layer><plate><layer top_z="5" type="1" extra="Embedder: old"/></plate></custom_gcodes_per_layer>'
        out = threemf.gcode_xml(xml, 1, [(7.0, "Embedder: new")])
        self.assertEqual((out.count("<plate>"), "Embedder: old" in out), (1, False))


def cavity(z0=15.8, z1=19.0, x=110.0, y=110.0):
    """A plate-frame pocket: a 6.4 mm cylinder from z0 to z1."""
    verts, tris = g.cylinder_mesh(6.4, z1 - z0)
    return verts, tris, g.translation(x, y, z0)


class Write(Base):
    def apply(self, src, out="out.3mf", plate=1, add=(), remove=(), pauses=()):
        pkg = threemf.read(src)
        path = os.path.join(self.tmp, out)
        threemf.write(pkg, path, plate, add, remove, pauses)
        return path

    def addition(self, pkg_path, item=0, name="Embedder 6x3 magnet (embedded)", **kw):
        pkg = threemf.read(pkg_path)
        verts, tris, t = cavity(**kw)
        return threemf.Addition(pkg.items[item].object_id, item, name, verts, tris, t)

    def test_add_pocket_and_pause(self):
        src = self.make(fixtures.cube)
        out = self.apply(src, add=[self.addition(src)], pauses=[(19.2, "Embedder: insert 1 x 6x3 magnet")])
        pkg = threemf.read(out)
        obj = pkg.objects["2"]
        self.assertEqual([p.subtype for p in obj.parts], ["normal_part", "negative_part"])
        new = obj.parts[-1]
        self.assertEqual(new.id, "3")   # global max id (2) + 1
        self.assertEqual(new.file, "3D/Objects/object_1.model")
        lo, hi = bbox(pkg.plate_mesh(pkg.items[0], new)[0])
        self.assertAlmostEqual(lo[2], 15.8, places=4)
        self.assertAlmostEqual(hi[2], 19.0, places=4)
        self.assertAlmostEqual((lo[0] + hi[0]) / 2, 110, places=4)
        self.assertEqual([(e.name, e.object_id) for e in pkg.embedder_parts()], [("Embedder 6x3 magnet (embedded)", "2")])
        (layer,) = pkg.layers
        self.assertEqual((layer.top_z, layer.type, layer.extra, layer.embedder), (19.2, "1", "Embedder: insert 1 x 6x3 magnet", True))
        with zipfile.ZipFile(out) as z:
            gcode = z.read("Metadata/custom_gcode_per_layer.xml").decode()
            settings = z.read("Metadata/model_settings.config").decode()
            model = z.read("3D/3dmodel.model").decode()
            sub = z.read("3D/Objects/object_1.model").decode()
        self.assertIn('<layer top_z="19.2" type="1" extruder="1" color="" extra="Embedder: insert 1 x 6x3 magnet" gcode=""/>', gcode)
        self.assertIn('<plate_info id="1"/>', gcode)
        self.assertIn('<mode value="MultiExtruder"/>', gcode)
        part = re.search(r'<part id="3" subtype="negative_part">.*?</part>', settings, re.S).group(0)
        self.assertIn('<metadata key="extruder" value="1"/>', part)
        self.assertRegex(part, r'<mesh_stat face_count="256" edges_fixed="0"')
        self.assertTrue(settings.index('<part id="3"') > settings.index('<part id="1"'), "appended last")
        comp = re.findall(r"<component [^>]*>", model)
        self.assertIn('objectid="3"', comp[-1])
        self.assertIn('p:path="/3D/Objects/object_1.model"', comp[-1])
        self.assertRegex(comp[-1], r'p:UUID="[0-9a-f-]{36}"')
        self.assertRegex(sub, r'<object id="3" p:UUID="[0-9a-f-]{36}" type="other">')
        matrix = re.search(r'key="matrix" value="([^"]+)"', part).group(1)
        transform = re.search(r'transform="([^"]+)"', comp[-1]).group(1)
        self.assertTrue(all(abs(a - b) < 1e-6 for a, b in zip(g.from_config(matrix), g.from_3mf(transform))))

    def test_part_extruder_is_escaped(self):
        part = ElementTree.fromstring(threemf._part_xml("7", "Embedder x", g.IDENTITY, '1"&<', 12))
        self.assertEqual([m.get("value") for m in part.iter("metadata") if m.get("key") == "extruder"], ['1"&<'])

    def test_no_model_settings_refuses_additions(self):
        src = self.make(fixtures.no_model_settings)
        with self.assertRaises(threemf.ThreeMFError) as cm:
            self.apply(src, add=[self.addition(src)])
        self.assertEqual(cm.exception.code, "no_model_settings")
        self.assertFalse(threemf.read(src).has_settings)
        self.assertTrue(threemf.read(self.make(fixtures.cube, name="ok.3mf")).has_settings)

    def test_untouched_entries_are_identical(self):
        src = self.make(fixtures.cube)
        out = self.apply(src, add=[self.addition(src)], pauses=[(19.2, "Embedder: x")])
        with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as b:
            for name in ("[Content_Types].xml", "_rels/.rels", "3D/_rels/3dmodel.model.rels", "Metadata/plate_1.png",
                         "Metadata/slice_info.config", "Metadata/project_settings.config"):
                self.assertEqual(a.read(name), b.read(name), name)
                self.assertEqual(a.getinfo(name).date_time, b.getinfo(name).date_time, name)
            self.assertEqual([n for n in a.namelist()], [n for n in b.namelist() if n != "Metadata/custom_gcode_per_layer.xml"])
        self.assertEqual(sorted(os.listdir(self.tmp)), ["out.3mf", "src.3mf"], "no temp or extracted files left")

    def test_inline_object_gets_its_mesh_in_the_main_model(self):
        src = self.make(fixtures.inline)
        out = self.apply(src, add=[self.addition(src)])
        pkg = threemf.read(out)
        new = pkg.objects["2"].parts[-1]
        self.assertEqual(new.file, "3D/3dmodel.model")
        with zipfile.ZipFile(out) as z:
            model = z.read("3D/3dmodel.model").decode()
        self.assertNotIn("p:path", model)
        self.assertLess(model.index('<object id="3"'), model.index('<object id="2"'), "defined before its parent")
        self.assertEqual(len(pkg.plate_mesh(pkg.items[0], new)[1]), 256 * 3)

    def test_one_line_xml(self):
        src = self.make(fixtures.cube)
        flat = os.path.join(self.tmp, "flat.3mf")
        with zipfile.ZipFile(src) as a, zipfile.ZipFile(flat, "w") as b:
            for info in a.infolist():
                data = a.read(info)
                if info.filename.endswith((".model", ".config")) and "project" not in info.filename:
                    data = data.replace(b"\n", b"")
                b.writestr(info, data)
        out = self.apply(flat, add=[self.addition(flat)], pauses=[(19.2, "Embedder: a")])
        with zipfile.ZipFile(out) as z:
            for name in ("3D/3dmodel.model", "3D/Objects/object_1.model", "Metadata/model_settings.config"):
                self.assertTrue(z.read(name).startswith(b"<?xml"), name)
        self.assertEqual(len(threemf.read(out).embedder_parts()), 1)

    def test_component_path_follows_the_file_of_the_first_part(self):
        src = self.make(fixtures.multipart_with_negative)
        with zipfile.ZipFile(src) as z:
            model = z.read("3D/3dmodel.model").decode()
        first, second = re.findall(r"<component [^>]*>", model)
        self.assertIn('objectid="1"', first)
        # the second (negative) component claims another file; the new part must follow part 1's file
        moved = model.replace(second, second.replace("/3D/Objects/object_1.model", "/3D/Objects/other.model"))
        other = '%s <resources>\n  <object id="2" type="model">\n%s  </object>\n </resources>\n <build/>\n</model>\n' % (
            fixtures.HEAD, fixtures.mesh_xml(fixtures.cylinder(3, 12)))
        alt = self.make(fixtures.multipart_with_negative, name="alt.3mf",
                        extra={"3D/3dmodel.model": moved, "3D/Objects/other.model": other})
        out = self.apply(alt, add=[self.addition(alt)])
        with zipfile.ZipFile(out) as z:
            last = re.findall(r"<component [^>]*>", z.read("3D/3dmodel.model").decode())[-1]
        self.assertIn('p:path="/3D/Objects/object_1.model"', last)

    def test_publish_falls_back_when_hard_links_fail(self):
        src = self.make(fixtures.cube)
        real = os.link

        def no_link(a, b):
            raise OSError(1, "links not supported")
        os.link = no_link
        self.addCleanup(setattr, os, "link", real)
        out = self.apply(src, pauses=[(19.2, "Embedder: a")])
        self.assertEqual(len(threemf.read(out).layers), 1)
        self.assertEqual(sorted(os.listdir(self.tmp)), ["out.3mf", "src.3mf"])

    def test_nothing_to_pause_writes_no_gcode_file(self):
        src = self.make(fixtures.cube)
        out = self.apply(src, add=[self.addition(src)])
        with zipfile.ZipFile(out) as z:
            self.assertNotIn("Metadata/custom_gcode_per_layer.xml", z.namelist())

    def test_mode_follows_the_filament_count_when_created(self):
        single = self.make(fixtures.build, settings=dict(fixtures.SETTINGS, filament_colour=["#FFFFFF"]))
        with zipfile.ZipFile(self.apply(single, pauses=[(19.2, "Embedder: a")])) as z:
            self.assertIn('<mode value="SingleExtruder"/>', z.read("Metadata/custom_gcode_per_layer.xml").decode())

    def test_spaced_sub_model(self):
        src = self.make(fixtures.spaced_submodel)
        pkg = threemf.read(self.apply(src, add=[self.addition(src)]))
        self.assertEqual(pkg.objects["2"].parts[-1].file, "3D/Objects/OrcaSlicer Badge Logo_47.model")

    def test_mirrored_item_writes_a_right_handed_matrix(self):
        src = self.make(fixtures.rotated_mirrored)
        out = self.apply(src, add=[self.addition(src, x=110, y=70)])
        pkg = threemf.read(out)
        new = pkg.objects["2"].parts[-1]
        self.assertGreater(g.det(new.matrix), 0)
        lo, hi = bbox(pkg.plate_mesh(pkg.items[0], new)[0])
        self.assertAlmostEqual((lo[0] + hi[0]) / 2, 110, places=4)
        self.assertAlmostEqual((lo[1] + hi[1]) / 2, 70, places=4)
        self.assertAlmostEqual(lo[2], 15.8, places=4)

    def test_user_pause_is_kept_and_embedder_pauses_are_replaced(self):
        src = self.make(fixtures.user_pause, z=5.0)
        first = self.apply(src, out="1.3mf", add=[self.addition(src)], pauses=[(19.2, "Embedder: a"), (3.0, "Embedder: b")])
        pkg = threemf.read(first)
        self.assertEqual([(l.top_z, l.embedder) for l in pkg.layers], [(3.0, True), (5.0, False), (19.2, True)])
        second = self.apply(first, out="2.3mf", pauses=[(7.0, "Embedder: c")])
        layers = threemf.read(second).layers
        self.assertEqual([(l.top_z, l.extra) for l in layers], [(5.0, ""), (7.0, "Embedder: c")])
        with zipfile.ZipFile(second) as z:
            self.assertIn('<mode value="SingleExtruder"/>', z.read("Metadata/custom_gcode_per_layer.xml").decode())

    def test_pause_on_plate_two_leaves_plate_one(self):
        src = self.make(fixtures.user_pause, z=5.0, items=[(0, "1 0 0 0 1 0 0 0 1 100 100 0"), (0, "1 0 0 0 1 0 0 0 1 407.2 100 0")],
                        plates=2, plate_items=[[0], [1]])
        out = self.apply(src, plate=2, pauses=[(9.0, "Embedder: p2")])
        layers = threemf.read(out).layers
        self.assertEqual([(l.plate, l.top_z) for l in layers], [(1, 5.0), (2, 9.0)])

    def test_layer_without_height_is_kept_on_write(self):
        xml = fixtures.user_pause_xml(5.0).replace("<mode", '<layer type="2" extruder="1" color="" extra="x" gcode=""/>\n<mode')
        src = self.make(fixtures.build, gcode_xml=xml)
        with zipfile.ZipFile(self.apply(src, pauses=[(19.2, "Embedder: a")])) as z:
            self.assertIn('<layer type="2" extruder="1" color="" extra="x" gcode=""/>', z.read("Metadata/custom_gcode_per_layer.xml").decode())

    def test_extra_is_escaped(self):
        src = self.make(fixtures.cube)
        out = self.apply(src, pauses=[(19.2, 'Embedder: <"a" & b>')])
        self.assertEqual(threemf.read(out).layers[0].extra, 'Embedder: <"a" & b>')

    def test_remove_embedder_part(self):
        src = self.make(fixtures.cube)
        first = self.apply(src, out="1.3mf", add=[self.addition(src)], pauses=[(19.2, "Embedder: a")])
        second = self.apply(first, out="2.3mf", remove=[("2", "3")])
        pkg = threemf.read(second)
        self.assertEqual([p.id for p in pkg.objects["2"].parts], ["1"])
        self.assertEqual(pkg.layers, ())
        with zipfile.ZipFile(second) as z:
            self.assertNotIn("<plate>", z.read("Metadata/custom_gcode_per_layer.xml").decode(), "no empty plate block")
        with zipfile.ZipFile(second) as a, zipfile.ZipFile(src) as b:
            for name in ("3D/3dmodel.model", "3D/Objects/object_1.model", "Metadata/model_settings.config"):
                self.assertNotIn('id="3"', a.read(name).decode(), name)
                self.assertNotIn('objectid="3"', a.read(name).decode(), name)
            self.assertEqual(len(a.read("3D/Objects/object_1.model")), len(b.read("3D/Objects/object_1.model")))

    def entries(self, path, names=("3D/3dmodel.model", "3D/Objects/object_1.model", "Metadata/model_settings.config")):
        with zipfile.ZipFile(path) as z:
            return {n: z.read(n).decode() for n in names}

    def test_orca_2_5_1_object_attributes_are_kept(self):
        src = self.make(fixtures.orca_251)
        first = self.apply(src, out="1.3mf", add=[self.addition(src)], pauses=[(19.2, "Embedder: a")])
        before = self.entries(src)["Metadata/model_settings.config"]
        after = self.entries(first)["Metadata/model_settings.config"]
        self.assertIn('<object id="2" auto_drop="1">', after)
        added = re.search(r'[ \t]*<part id="3".*?</part>\n', after, re.S).group(0)
        self.assertEqual(after.replace(added, ""), before, "only the new part is added")
        self.assertEqual([e.object_id for e in threemf.read(first).embedder_parts()], ["2"])
        second = self.apply(first, out="2.3mf", remove=[("2", "3")])
        self.assertEqual(self.entries(second), self.entries(src))

    def test_reordered_attributes_and_single_quotes(self):
        src = self.make(fixtures.odd_attributes)
        first = self.apply(src, out="1.3mf", add=[self.addition(src)], pauses=[(19.2, "Embedder: a")])
        pkg = threemf.read(first)
        self.assertEqual([p.id for p in pkg.objects["2"].parts], ["1", "3"], "ids in single quotes count")
        self.assertEqual([(l.top_z, l.extra) for l in pkg.layers], [(19.2, "Embedder: a")], "the old pause is replaced")
        got = self.entries(first)
        for name, text in self.entries(src).items():
            for tag in re.findall(r"<(?:object|part|component)\b[^>]*>", text):
                self.assertIn(tag, got[name], "kept byte for byte")
        last = re.findall(r"<component\b[^>]*>", got["3D/3dmodel.model"])[-1]
        self.assertIn("p:path='/3D/Objects/object_1.model'", last)
        with zipfile.ZipFile(first) as z:
            self.assertIn("<mode value='SingleExtruder'/>", z.read("Metadata/custom_gcode_per_layer.xml").decode())
        second = self.apply(first, out="2.3mf", remove=[("2", "3")])
        self.assertEqual(self.entries(second), self.entries(src))
        self.assertEqual(threemf.read(second).layers, ())

    def test_gcode_plate_and_layer_attributes_in_any_form(self):
        out = threemf.gcode_xml(fixtures.ODD_GCODE, 1, [(7.0, "Embedder: new")])
        self.assertNotIn("Embedder: old", out)
        self.assertIn('extra="Embedder: new"', out)
        self.assertEqual(out.count("<plate_info"), 1)
        self.assertEqual(threemf.gcode_xml(fixtures.ODD_GCODE, 2, []), fixtures.ODD_GCODE)

    def test_user_layer_xml_survives_open_and_embedded_exports(self):
        for n, command in enumerate(("M117 A > B", "M117 A &gt; B")):
            for paired in (False, True):
                xml = fixtures.user_pause_xml(19.2, gcode=command)
                if paired:
                    xml = xml.replace('"/>\n<mode', '"></layer>\n<mode')
                if n:
                    xml = xml.replace("<plate>", '<plate label="α > β">')
                xml = xml.replace("<mode", '<!-- keep > --><unknown data=">"/><mode')
                src = self.make(fixtures.build, gcode_xml=xml)
                for mode in ("open", "embedded"):
                    out = self.apply(src, out=f"{n}-{paired}-{mode}.3mf",
                                     add=[self.addition(src, name=f"Embedder 6x3 magnet ({mode})")],
                                     pauses=[] if mode == "open" else [(5, "Embedder: new")])
                    with zipfile.ZipFile(out) as z:
                        raw = z.read(threemf.GCODES).decode()
                    layers = ElementTree.fromstring(raw).findall("./plate/layer")
                    self.assertEqual([l.get("gcode") for l in layers if l.get("type") == "2"], ["M117 A > B"])
                    self.assertIn('<!-- keep > --><unknown data=">"/>', raw)
                    self.assertIn(next(line for line in xml.splitlines() if line.startswith("<layer")), raw)
                    self.assertEqual(len(layers), 1 if mode == "open" else 2)

    def test_user_command_with_embedder_text_is_not_a_plugin_pause(self):
        xml = fixtures.user_pause_xml(19.2, extra="Embedder: my note", gcode="M117 A > B")
        self.assertFalse(threemf._layers(xml)[0].embedder)
        self.assertEqual(threemf.gcode_xml(xml, 1, []), xml)

    def test_components_stay_under_their_parent_in_compact_xml(self):
        main = "3D/3dmodel.model"
        for n, sub in enumerate((None, "3D/Objects/object_1.model")):
            src = self.make(fixtures.build, submodel=sub)
            fixtures._rewrite(src, {main: lambda t: re.sub(
                r"<components>.*?</components>", lambda m: m[0].replace("\n", ""), t, flags=re.S)})
            out = self.apply(src, out=f"compact{n}.3mf", add=[self.addition(src)])
            with zipfile.ZipFile(out) as z:
                root = ElementTree.fromstring(z.read(main))
            obj = root.find(".//{*}object[@id='2']")
            self.assertEqual([c.get("objectid") for c in obj.findall("{*}components/{*}component")], ["1", "3"])
            self.assertEqual(obj.findall("{*}component"), [])

    def test_ambiguous_plate_layout_is_refused_before_publication(self):
        xml = fixtures.user_pause_xml(5).replace("</plate>", '</plate><plate><plate_info id="1"/></plate>')
        src = self.make(fixtures.build, gcode_xml=xml)
        with self.assertRaises(threemf.ThreeMFError) as refused:
            self.apply(src, pauses=[(3, "Embedder: new")])
        self.assertEqual(refused.exception.code, "xml_layout")
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "out.3mf")))

    def test_preserve_unrelated_xml_when_the_last_owned_pause_goes(self):
        xml = fixtures.ODD_GCODE.replace("<mode", "<!--保留--><mode")
        changed = threemf.gcode_xml(xml, 1, [])
        self.assertIn("<!--保留-->", changed)
        self.assertNotIn("Embedder: old", changed)
        for marker, replacement in (("<mode ", '<mode note="keep" '), ("<plate_info ", '<plate_info title="keep" ')):
            xml = fixtures.ODD_GCODE.replace(marker, replacement)
            changed = threemf.gcode_xml(xml, 1, [])
            self.assertIn(replacement, changed)
            self.assertNotIn("Embedder: old", changed)
        for base in ("<custom_gcodes_per_layer/>", "<custom_gcodes_per_layer><plate/></custom_gcodes_per_layer>"):
            xml = threemf.gcode_xml(base, 1, [(1, "Embedder: new")])
            self.assertEqual(ElementTree.fromstring(xml).find("plate/layer").get("extra"), "Embedder: new")

    def test_reject_non_sibling_layers_and_components(self):
        xml = fixtures.user_pause_xml(5).replace("<layer", "<group><layer").replace("<mode", "</group><mode")
        with self.assertRaisesRegex(threemf.ThreeMFError, "layer"):
            threemf.gcode_xml(xml, 1, [(5, "Embedder: new")])
        src = self.make(fixtures.cube)
        fixtures._rewrite(src, {"3D/3dmodel.model": lambda t: t.replace("<components>", "").replace("</components>", "")})
        with self.assertRaisesRegex(threemf.ThreeMFError, "component"):
            threemf.read(src)

    def test_unexpected_content_in_an_owned_pause_cannot_be_silently_removed(self):
        for payload in ("<custom/>", "M117 hand edited", "<!--keep-->", "<?keep text?>"):
            xml = fixtures.ODD_GCODE.replace("gcode=''/>", "gcode=''>" + payload + "</layer>")
            with self.assertRaisesRegex(threemf.ThreeMFError, "layer"):
                threemf.gcode_xml(xml, 1, [])
        xml = fixtures.ODD_GCODE.replace("top_z='5'", "")
        self.assertEqual(threemf.gcode_xml(xml, 1, []), xml)

    def test_removing_a_shared_mesh_keeps_the_other_object_valid(self):
        for n, sub in enumerate((None, "3D/Objects/object_1.model")):
            objects = [fixtures.cube_object("First"), fixtures.cube_object("Other")]
            for obj, label in zip(objects, ("Embedder 6x3 magnet (open)", "User hole")):
                obj["parts"].append(fixtures.part(label, fixtures.box(5, 5, 5), "negative_part"))
            main = "3D/3dmodel.model"
            src = self.make(fixtures.build, objects=objects, items=[(0, fixtures.IDENT), (1, fixtures.IDENT)], submodel=sub)
            fixtures._rewrite(src, {main: lambda t: t.replace('objectid="4"', 'objectid="2"'),
                                    threemf.SETTINGS: lambda t: t.replace('<part id="4"', '<part id="2"')})
            out = self.apply(src, out=f"shared{n}.3mf", remove=[("5", "2")])
            pkg = threemf.read(out)
            self.assertEqual([p.id for p in pkg.objects["5"].parts], ["1"])
            self.assertEqual([p.name for p in pkg.objects["6"].parts][-1], "User hole")
            with zipfile.ZipFile(out) as z:
                mesh = ElementTree.fromstring(z.read(sub or main))
                self.assertIsNotNone(mesh.find("./{*}resources/{*}object[@id='2']/{*}mesh"))

    def test_remove_refuses_other_parts(self):
        src = self.make(fixtures.multipart_with_negative)
        with self.assertRaises(threemf.ThreeMFError) as cm:
            self.apply(src, remove=[("3", "2")])
        self.assertEqual(cm.exception.code, "not_embedder_part")

    def test_remove_names_the_object_too(self):
        """Part ids are scoped per model file: an Embedder pocket's id under another object removes nothing there."""
        src = self.make(lambda path: fixtures.build(path, objects=[fixtures.cube_object("a"), fixtures.cube_object("b")],
                                                    items=[(0, "1 0 0 0 1 0 0 0 1 60 100 0"), (1, "1 0 0 0 1 0 0 0 1 160 100 0")]))
        first = self.apply(src, out="1.3mf", add=[self.addition(src, item=1)], pauses=[(19.2, "Embedder: a")])
        (pocket_,) = threemf.read(first).embedder_parts()
        with self.assertRaises(threemf.ThreeMFError) as cm:
            self.apply(first, out="2.3mf", remove=[("3", pocket_.id)])   # the first object: not its pocket
        self.assertEqual(cm.exception.code, "not_embedder_part")
        second = threemf.read(self.apply(first, out="3.3mf", remove=[(pocket_.object_id, pocket_.id)]))
        self.assertEqual(second.embedder_parts(), ())
        self.assertEqual([[p.id for p in o.parts] for o in second.objects.values()], [["1"], ["2"]])

    def test_cut_object_refused(self):
        cut = '<?xml version="1.0" encoding="utf-8"?>\n<objects>\n <object id="1">\n  <cut_id id="5" check_sum="1" connectors_cnt="1"/>\n </object>\n</objects>\n'
        src = self.make(fixtures.cube, extra={"Metadata/cut_information.xml": cut})
        with self.assertRaises(threemf.ThreeMFError) as cm:
            self.apply(src, add=[self.addition(src)])
        self.assertEqual(cm.exception.code, "cut_object")
        self.assertEqual(cm.exception.detail, next(iter(threemf.read(src, FALLBACK).objects.values())).name)   # the bare name, for the page

    def test_cut_connectors_also_protect_a_preexisting_pocket_from_removal(self):
        src = self.make(fixtures.cube)
        first = self.apply(src, out="first.3mf", add=[self.addition(src)])
        with zipfile.ZipFile(first, "a") as z:
            z.writestr(threemf.CUT, '<objects><object id="1"><cut_id id="5" check_sum="1" connectors_cnt="1"/></object></objects>')
        (part,) = threemf.read(first).embedder_parts()
        with self.assertRaises(threemf.ThreeMFError) as cm:
            self.apply(first, remove=[(part.object_id, part.id)])
        self.assertEqual((cm.exception.code, cm.exception.detail), ("cut_object", "cube"))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "out.3mf")))

    def test_ids_stay_unique_over_several_additions(self):
        src = self.make(fixtures.two_instances)
        out = self.apply(src, add=[self.addition(src, item=0, x=60), self.addition(src, item=1, x=160)])
        with zipfile.ZipFile(out) as z:
            ids = re.findall(r'<object id="(\d+)"', z.read("3D/3dmodel.model").decode() + z.read("3D/Objects/object_1.model").decode())
        self.assertEqual(sorted(ids, key=int), ["1", "2", "3", "4"])

    def test_apply_twice_gives_the_same_project(self):
        src = self.make(fixtures.cube)

        def run(name):
            out = self.apply(src, out=name, add=[self.addition(src)], pauses=[(19.2, "Embedder: a")])
            with zipfile.ZipFile(out) as z:
                return {n: re.sub(r'UUID="[^"]+"', "", z.read(n).decode("utf-8", "replace")) for n in z.namelist()}

        self.assertEqual(run("a.3mf"), run("b.3mf"))

    def test_existing_output_is_not_overwritten(self):
        src = self.make(fixtures.cube)
        out = self.apply(src)
        with self.assertRaises(threemf.ThreeMFError) as cm:
            threemf.write(threemf.read(src), out, 1, (), (), ())
        self.assertEqual(cm.exception.code, "exists")

    def test_bed_project_json_and_publish_fallbacks(self):
        from unittest import mock
        self.assertEqual(threemf._bed("0x0,256x0,256x256,0x256"), ((0.0, 0.0), (256.0, 256.0)))
        self.assertIsNone(threemf._bed(["0xbad", "1x1", "2x2"]))
        src_no_proj = os.path.join(self.tmp, "noproj.3mf")
        fixtures.build(src_no_proj)
        with zipfile.ZipFile(src_no_proj) as z:
            entries = [(i.filename, z.read(i)) for i in z.infolist() if i.filename != threemf.PROJECT]
        with zipfile.ZipFile(src_no_proj, "w") as z:
            for n, d in entries:
                z.writestr(n, d)
        self.assertEqual(threemf.read(src_no_proj).project, {})
        src_bad_proj = self.make(fixtures.cube, name="badproj.3mf", extra={threemf.PROJECT: "{not json"})
        self.assertEqual(threemf.read(src_bad_proj).project, {})

        # _publish fallback when os.link raises FileExistsError -> exists, and when os.link raises OSError -> shutil.copyfile
        tmp_f = os.path.join(self.tmp, "tmp.txt")
        dst_f = os.path.join(self.tmp, "dst.txt")
        with open(tmp_f, "w") as f:
            f.write("ok")
        with mock.patch("os.link", side_effect=OSError("no hardlink")):
            threemf._publish(tmp_f, dst_f)
        self.assertTrue(os.path.isfile(dst_f))
        with open(tmp_f, "w") as f:
            f.write("ok2")
        with self.assertRaises(threemf.ThreeMFError) as cm:
            threemf._publish(tmp_f, dst_f)
        self.assertEqual(cm.exception.code, "exists")

    def test_a_printable_area_point_without_y_is_unknown_not_a_crash(self):
        """A malformed printable_area ("200" with no y) reads as no bed, as a non-number does, not an IndexError."""
        self.assertIsNone(threemf._bed(["0x0", "200", "200x200"]))
        self.assertIsNone(threemf._bed("0x0,200,200x200,0x200"))
        src = self.make(fixtures.build, settings={**fixtures.SETTINGS, "printable_area": ["0x0", "200", "200x200", "0x200"]})
        self.assertIsNone(threemf.read(src).bed)


if __name__ == "__main__":
    unittest.main()
