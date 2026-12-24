"""Edge cases of reading, writing and the job lifecycle that the module tests do not reach: malformed packages, races
between a load and a newer one, file system failures while writing, and the fridge advisory without a bottom face."""

import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "src", "embedder"), os.path.join(ROOT, "tests")]
import fixtures  # noqa: E402
import geometry  # noqa: E402
import session  # noqa: E402
import settings  # noqa: E402
import threemf  # noqa: E402

MAIN = "3D/3dmodel.model"
SUB = "3D/Objects/object_1.model"
OPEN = fixtures.OPEN_POCKET
NO_BED = {k: v for k, v in fixtures.SETTINGS.items() if k != "printable_area"}


def rezip(path, **edits):
    """Rewrite entries of a zip: name -> function of the old text."""
    with zipfile.ZipFile(path) as z:
        entries = [(i.filename, z.read(i)) for i in z.infolist()]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries:
            fn = edits.get(name)
            z.writestr(name, fn(data.decode("utf-8")).encode("utf-8") if fn else data)
    return path


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def path(self, name="src.3mf"):
        return os.path.join(self.tmp, name)

    def code(self, fn, *a, **kw):
        with self.assertRaises(threemf.ThreeMFError) as cm:
            fn(*a, **kw)
        return cm.exception.code


class ReadEdges(Tmp):
    def test_a_relationship_to_a_missing_model_is_no_model(self):
        src = fixtures.build(self.path(), extra={"_rels/.rels": fixtures.rels(["3D/elsewhere.model"])})
        self.assertEqual(self.code(threemf.read, src), "no_model")

    def test_a_percent_encoded_component_path_finds_its_file(self):
        src = fixtures.build(self.path(), submodel="3D/Objects/object 1.model")
        rezip(src, **{MAIN: lambda t: t.replace("object 1.model", "object%201.model")})
        pkg = threemf.read(src)
        self.assertEqual(pkg.objects[next(iter(pkg.objects))].parts[0].file, "3D/Objects/object 1.model")

    def test_a_component_path_to_no_file_is_missing_model_file(self):
        src = rezip(fixtures.build(self.path()), **{MAIN: lambda t: t.replace(SUB, "3D/Objects/gone.model")})
        self.assertEqual(self.code(threemf.read, src), "missing_model_file")

    def test_broken_xml_is_bad_xml(self):
        src = rezip(fixtures.build(self.path()), **{SUB: lambda t: t[:len(t) // 2]})
        self.assertEqual(self.code(threemf.read, src), "bad_xml")

    def test_a_triangle_past_the_vertices_is_bad_mesh(self):
        src = fixtures.build(self.path(), objects=[{"name": "x", "parts": [fixtures.part("x", ([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 7)]))]}])
        self.assertEqual(self.code(threemf.read, src), "bad_mesh")

    def test_an_empty_mesh_has_no_box(self):
        src = fixtures.build(self.path(), objects=[fixtures.cube_object(), {"name": "e", "parts": [fixtures.part("e", ([], []))]}],
                             items=[(0, "1 0 0 0 1 0 0 0 1 100 100 0"), (1, "1 0 0 0 1 0 0 0 1 100 100 0")])
        mesh = threemf.read(src).meshes[(SUB, "2")]
        self.assertEqual((len(mesh.positions), mesh.bbox), (0, ()))

    def test_a_component_of_components_is_refused(self):
        def nest(t):   # the first part's mesh object becomes a component of the second part's mesh
            return t.replace('<object id="1"', '<object id="9" type="model"><components><component objectid="1"/></components></object>\n'
                                               '  <object id="1"', 1)
        src = fixtures.build(self.path(), submodel=None)
        rezip(src, **{MAIN: lambda t: nest(t).replace('objectid="1" p:UUID', 'objectid="9" p:UUID')})
        self.assertEqual(self.code(threemf.read, src), "nested_components")

    def test_an_unlisted_item_on_a_second_plate_needs_the_bed(self):
        src = fixtures.build(self.path(), plates=2, plate_items=[[], []], settings=NO_BED)
        self.assertEqual(self.code(threemf.read, src), "no_bed")

    def test_an_unlisted_item_off_every_plate_has_no_plate(self):
        src = fixtures.build(self.path(), plates=2, plate_items=[[], []], items=[(0, "1 0 0 0 1 0 0 0 1 -5000 -5000 0")])
        (item,) = threemf.read(src).items
        self.assertIsNone(item.plate)

    def test_an_unlisted_item_whose_parts_are_all_negative_has_no_plate(self):
        obj = {"name": "n", "parts": [fixtures.part("n", fixtures.box(5, 5, 5), "negative_part")]}
        src = fixtures.build(self.path(), objects=[obj], plates=2, plate_items=[[], []])
        (item,) = threemf.read(src).items
        self.assertIsNone(item.plate)

    def test_a_plate_instance_id_that_is_not_a_number_is_not_listed(self):
        src = rezip(fixtures.build(self.path()), **{threemf.SETTINGS: lambda t: t.replace('key="instance_id" value="0"', 'key="instance_id" value="x"')})
        self.assertEqual(threemf.read(src).listed, {})


class WriteEdges(Tmp):
    def test_without_a_production_prefix_the_new_part_has_no_uuid(self):
        src = rezip(fixtures.build(self.path(), submodel=None),
                    **{MAIN: lambda t: t.replace(' xmlns:p="%s" requiredextensions="p"' % fixtures.PROD, "").replace(' p:UUID="', ' data-u="')})
        pkg = threemf.read(src)
        v, t = geometry.cylinder_mesh(6, 3)
        out = self.path("out.3mf")
        threemf.write(pkg, out, 1, [threemf.Addition(pkg.items[0].object_id, 0, "Embedder 6x3 magnet (open)", v, t,
                                                     geometry.translation(100, 100, 18))])
        with zipfile.ZipFile(out) as z:
            main = z.read(MAIN).decode()
        self.assertIn('type="other"', main)
        self.assertNotIn("UUID", main.split('type="other"')[0].rsplit("<object", 1)[1])

    def test_xml_that_is_not_where_expected_is_xml_layout(self):
        doc = threemf._Xml(b"<config><empty/></config>")
        self.assertEqual(self.code(doc.root.one, "object"), "xml_layout")
        self.assertEqual(self.code(doc.before, doc.root.one("empty").close, "x"), "xml_layout")
        self.assertEqual(self.code(doc.root.one, "part"), "xml_layout")
        self.assertEqual(self.code(threemf.gcode_xml, "<other/>", 1, ((1.0, "Embedder: insert 1 x a"),)), "xml_layout")

    def test_one_line_xml_gets_the_block_right_before_the_tag(self):
        doc = threemf._Xml(b"<a><b/></a>")
        doc.before(doc.root.close, "<c/>")
        self.assertEqual(doc.result(), b"<a><b/><c/></a>")

    def test_an_addition_to_an_unknown_or_plain_object_is_refused(self):
        pkg = threemf.read(fixtures.build(self.path()))
        add = threemf.Addition("404", 0, "Embedder x (open)", (), (), geometry.IDENTITY)
        self.assertEqual(self.code(threemf.write, pkg, self.path("a.3mf"), 1, [add]), "unsupported_object")
        self.assertFalse(os.path.exists(self.path("a.3mf")))

    def test_a_layer_with_an_unreadable_height_is_kept_first(self):
        xml = fixtures.user_pause_xml(5).replace('top_z="5"', 'top_z="high"')
        out = threemf.gcode_xml(xml, 1, ((2.0, "Embedder: insert 1 x a"),))
        self.assertLess(out.index('top_z="high"'), out.index('top_z="2"'))
        no_z = fixtures.user_pause_xml(5).replace(' top_z="5"', "")
        self.assertLess(threemf.gcode_xml(no_z, 1, ((2.0, "Embedder: x"),)).index('type="2"'),
                        threemf.gcode_xml(no_z, 1, ((2.0, "Embedder: x"),)).index('top_z="2"'))

    def test_publish_without_links_refuses_an_existing_file(self):
        src, dst = self.path("t"), self.path("d")
        for p in (src, dst):
            with open(p, "w") as f:
                f.write("x")
        with mock.patch("os.link", side_effect=OSError("no links")):
            self.assertEqual(self.code(threemf._publish, src, dst), "exists")

    def test_a_failed_copy_leaves_no_half_file(self):
        src, dst = self.path("t"), self.path("d")
        with open(src, "w") as f:
            f.write("x")
        with mock.patch("os.link", side_effect=OSError("no links")), mock.patch("shutil.copyfileobj", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                threemf._publish(src, dst)
        self.assertFalse(os.path.exists(dst))


class SessionEdges(Tmp):
    def setUp(self):
        super().setUp()
        self.store = settings.Store()
        self.s = session.Session(self.tmp, self.store.effective)

    def load(self, builder=fixtures.cube, **kw):
        job_id, source = self.s.new_job()
        builder(source, **kw)
        return self.s.load(job_id, "p.3mf", 1, {})

    def err(self, fn, *a):
        with self.assertRaises(session.SessionError) as cm:
            fn(*a)
        return cm.exception.code

    def test_a_layer_height_profile_blocks_embedded_pockets(self):
        r = self.load(fixtures.build, extra={threemf.PROFILE: "object_id=1|0.2|0.2"})
        self.assertEqual(r["objects"][0]["embedded_block"], "variable_layer_height")

    def test_a_face_without_area_is_bad_triangle(self):
        v, t = fixtures.box(20, 20, 20)
        obj = {"name": "d", "parts": [fixtures.part("d", (v, t + [(0, 1, 1)]))]}
        r = self.load(fixtures.build, objects=[obj])
        args = {"job": r["job"], "object": 0, "part": 0, "tri": 12, "point": [100, 100, 0], "preset": "magnet-disc-6x3", "mode": "open"}
        self.assertEqual(self.err(self.s.plan, args), "bad_triangle")

    def test_a_replaced_load_that_fails_to_parse_is_stale_not_its_parse_error(self):
        first, source = self.s.new_job()
        with open(source, "wb") as f:
            f.write(b"junk")
        self.s.new_job()
        with mock.patch.object(session.Session, "_is_pending", side_effect=[True, False]):
            self.assertEqual(self.err(self.s.load, first, "", 1, {}), "stale_job")

    def test_a_read_error_while_loading(self):
        job, _ = self.s.new_job()
        with mock.patch.object(session.threemf, "read", side_effect=OSError("gone")):
            with self.assertRaises(OSError):
                self.s.load(job, "", 1, {})
            self.s.new_job()
            with mock.patch.object(session.Session, "_is_pending", side_effect=[True, False]):
                self.assertEqual(self.err(self.s.load, job, "", 1, {}), "stale_job")

    def test_a_newer_load_during_the_parse_wins(self):
        job, source = self.s.new_job()
        fixtures.cube(source)
        real = self.s._entries
        self.s._entries = lambda *a: (self.s.new_job(), real(*a))[1]
        self.assertEqual(self.err(self.s.load, job, "", 1, {}), "stale_job")
        self.assertIsNone(self.s.job)

    def test_plan_with_fridge_others_that_are_not_pockets_or_do_not_plan(self):
        r = self.load(fixtures.build, objects=[fixtures.cube_object("c", size=40)])
        item = self.s.auto_fridge({"job": r["job"], "object": 0, "count": 1})["items"][0]
        bad = {**item["args"], "mode": "sideways"}
        out = self.s.plan({"job": r["job"], **item["args"], "others": [7, bad, {**item["args"], "fridge": True, "tri": 9999}]})
        self.assertIsNone(out["blocked"])

    def test_planning_a_fridge_pocket_again_reuses_the_mesh_scan(self):
        r = self.load(fixtures.build, objects=[fixtures.cube_object("c", size=40)])
        with mock.patch.object(geometry, "open_edge_count", wraps=geometry.open_edge_count) as scan:
            item = self.s.auto_fridge({"job": r["job"], "object": 0, "count": 1})["items"][0]
            args = {"job": r["job"], **item["args"], "fridge": True}
            for _ in range(2):
                self.assertIsNone(self.s.plan(args)["blocked"])
        self.assertEqual(scan.call_count, 1)

    def test_a_fridge_pocket_on_a_part_with_no_bottom_face_is_uncertain(self):
        tri = ([(90, 90, 5), (110, 90, 5), (90, 110, 5)], [(0, 1, 2)])
        r = self.load(fixtures.build, objects=[{"name": "t", "parts": [fixtures.part("t", tri)]}], items=[(0, fixtures.IDENT)])
        args = {"job": r["job"], "object": 0, "part": 0, "tri": 0, "point": [95, 95, 5], "preset": "magnet-disc-6x3",
                "mode": "open", "fridge": True}
        self.assertIn("hold_uncertain", self.s.plan(args)["warnings"])

    def test_all_objects_plans_each_object_once_whatever_its_instances(self):
        r = self.load(fixtures.build, objects=[fixtures.cube_object("c", size=40)],
                      items=[(0, "1 0 0 0 1 0 0 0 1 50 100 0"), (0, "1 0 0 0 1 0 0 0 1 150 100 0")])
        res = self.s.auto_fridge({"job": r["job"], "object": "all", "count": 1})
        self.assertEqual([it["args"]["object"] for it in res["items"]], [0])

    def test_a_write_that_fails_on_disk(self):
        r = self.load()
        args = {"job": r["job"], "pockets": [OPEN], "remove": []}
        with mock.patch.object(session.threemf, "write", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.s.apply(args)
            with mock.patch.object(session.Session, "_is_current", return_value=False):
                self.assertEqual(self.err(self.s.apply, args), "stale_job")
        self.assertFalse(self.s.job.applied)

    def test_a_newer_load_during_the_write_is_not_marked_applied(self):
        r = self.load()
        newer = session.replace(self.s.job, id="other")
        real = self.s._write

        def write(*a):
            out = real(*a)
            self.s.job = newer
            return out
        self.s._write = write
        self.s.apply({"job": r["job"], "pockets": [OPEN], "remove": []})
        self.assertFalse(self.s.job.applied)

    def test_deleting_copies_that_are_already_gone_or_cannot_be_listed(self):
        self.assertEqual(self.s._delete([session.Copy(self.path("gone.3mf"), 1, 2, 3, 4, 10, 1234)]), (0, 0, 0))
        with mock.patch.object(session.Session, "_old_copies", side_effect=OSError("gone")):
            self.assertEqual(self.s._prune(), 0)


if __name__ == "__main__":
    unittest.main()
