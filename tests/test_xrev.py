"""Findings of the outside review (2026-12): each test failed before its fix."""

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
import geometry as g  # noqa: E402
import session  # noqa: E402
import settings  # noqa: E402
import threemf  # noqa: E402

MAIN = "3D/3dmodel.model"


def rot_x(deg):
    m = g.rotation_z(deg)   # the same numbers, moved onto the Y-Z plane
    c, s = m[0], m[4]
    return (1.0, 0.0, 0.0, 0.0, 0.0, c, -s, 0.0, 0.0, s, c, 0.0, 0.0, 0.0, 0.0, 1.0)


def chain(*ms):
    out = g.IDENTITY
    for m in ms:
        out = g.mul(out, m)
    return out


CENTRE = g.translation(-10, -10, -10)   # fixtures.box(20, 20, 20) spans 0..20: its centre to the origin
LYING = chain(g.translation(100, 100, 10), rot_x(90), CENTRE)                       # instance 0: the cube on its side
WORLD_TURN = chain(g.translation(150, 100, 10), g.rotation_z(90), rot_x(90), CENTRE)   # a copy turned about the bed's Z
LOCAL_TURN = chain(g.translation(150, 100, 10), rot_x(90), g.rotation_z(90), CENTRE)   # a copy turned about its own Z


class Tmp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def path(self, name):
        return os.path.join(self.dir, name)


class InstancesRigid(Tmp):
    """Finding 1. A pocket is planned in the plate frame on instance 0 and stored in the object frame through
    inverse(m0); copy k shows it at m_k * inverse(m0). An embedded cavity prints right on every copy only when that
    product keeps it upright at the same heights. The test measures that on a written and re-read project, then
    asks instances_rigid() the same question."""

    def copies_upright(self, m1):
        src = fixtures.build(self.path("src.3mf"), items=[(0, g.to_3mf(LYING)), (0, g.to_3mf(m1))])
        pkg = threemf.read(src)
        oid = pkg.items[0].object_id
        verts, tris = g.cylinder_mesh(6, 3)
        add = threemf.Addition(oid, pkg.items[0].index, "Embedder 6x3 magnet (embedded)", verts, tris, g.translation(100, 100, 15))
        out = self.path("out.3mf")
        threemf.write(pkg, out, 1, [add])
        back = threemf.read(out)
        part = next(p for p in back.objects[oid].parts if p.subtype == "negative_part")

        def z_range(item):
            zs = back.plate_mesh(item, part)[0][2::3]
            return round(min(zs), 4), round(max(zs), 4)
        first, copy = (z_range(i) for i in back.items)
        self.assertEqual(first, (15.0, 18.0), "instance 0 holds the cavity where it was planned")
        return copy == first, pkg.instances_rigid(oid)

    def test_a_copy_turned_about_the_bed_axis_prints_its_pocket_upright_and_is_allowed(self):
        upright, rigid = self.copies_upright(WORLD_TURN)
        self.assertTrue(upright, "measured: the copy's cavity spans the same heights")
        self.assertTrue(rigid, "so pockets must not be refused")

    def test_a_copy_turned_about_its_own_tilted_axis_tips_its_pocket_and_is_refused(self):
        upright, rigid = self.copies_upright(LOCAL_TURN)
        self.assertFalse(upright, "measured: the copy's cavity lies on its side")
        self.assertFalse(rigid, "so pockets must be refused")

    def test_a_flattened_instance_is_not_rigid_rather_than_an_error(self):
        flat = (1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)
        pkg = threemf.read(fixtures.build(self.path("src.3mf")))
        oid = pkg.items[0].object_id
        items = (threemf.Item(0, oid, flat, True, 1), threemf.Item(1, oid, g.translation(50, 0, 0), True, 1))
        self.assertFalse(threemf.Package(**{**pkg.__dict__, "items": items}).instances_rigid(oid))


class AddPartReference(Tmp):
    """Finding 2: the new part takes its file and p:path from a part that stays, not from one being removed."""

    def test_adding_while_removing_the_first_listed_part_keeps_a_readable_project(self):
        pkg = threemf.read(fixtures.build(self.path("src.3mf")))
        oid = pkg.items[0].object_id
        verts, tris = g.cylinder_mesh(6, 3)

        def add(z):
            return threemf.Addition(oid, pkg.items[0].index, "Embedder 6x3 magnet (open)", verts, tris, g.translation(100, 100, z))
        once = self.path("once.3mf")
        threemf.write(pkg, once, 1, [add(17)])
        with zipfile.ZipFile(once) as z:   # put the Embedder part first, as a reorder in OrcaSlicer does
            entries = [(i, z.read(i)) for i in z.infolist()]
        reordered = self.path("reordered.3mf")
        with zipfile.ZipFile(reordered, "w", zipfile.ZIP_DEFLATED) as z:
            for info, data in entries:
                if info.filename == MAIN:
                    text = data.decode()
                    comps = [l for l in text.split("\n") if "<component " in l]
                    text = text.replace(comps[0] + "\n" + comps[1], comps[1] + "\n" + comps[0])
                    data = text.encode()
                z.writestr(info, data)
        pkg2 = threemf.read(reordered)
        first = pkg2.objects[oid].parts[0]
        self.assertEqual(first.subtype, "negative_part", "the Embedder part is listed first")
        out = self.path("out.3mf")
        threemf.write(pkg2, out, 1, [add(15)], [(oid, first.id)])
        back = threemf.read(out)
        self.assertEqual(sorted(p.subtype for p in back.objects[oid].parts), ["negative_part", "normal_part"])


class CopiesListedWhileDeleted(Tmp):
    """Finding 4: a copy another window deletes between the listing and the stat is skipped."""

    def test_a_copy_gone_before_its_stat_is_skipped(self):
        s = session.Session(self.dir, settings.Store().effective)
        names = ["P-embedder-20250101-00000%d-abcdef.3mf" % n for n in range(3)]
        for n in names:
            with open(self.path(n), "wb") as f:
                f.write(b"x")
        real = os.stat

        def stat(p, *a, **kw):
            if str(p).endswith(names[1]):
                raise FileNotFoundError(p)
            return real(p, *a, **kw)
        # listed, checked as a file, then deleted by the other window before the size is read
        with mock.patch("os.path.isfile", return_value=True), mock.patch("os.stat", stat), mock.patch("os.lstat", stat):
            self.assertEqual(s.copies_status()["kept"] + s.copies_status()["count"], 2)


    def test_a_folder_or_link_named_like_a_copy_is_not_one(self):
        s = session.Session(self.dir, settings.Store().effective)
        os.mkdir(self.path("P-embedder-20250101-000000-abcdef.3mf"))
        with open(self.path("real.bin"), "wb") as f:
            f.write(b"x")
        os.symlink(self.path("real.bin"), self.path("P-embedder-20250101-000001-abcdef.3mf"))
        self.assertEqual(s.copies_status(), {"count": 0, "bytes": 0, "kept": 0})


class NonFiniteVertices(Tmp):
    """Finding 5."""

    def test_a_vertex_that_is_not_a_finite_number_is_a_bad_mesh(self):
        for bad in ("NaN", "inf", "-inf", "1e300"):
            src = fixtures.build(self.path("src.3mf"))
            with zipfile.ZipFile(src) as z:
                entries = [(i, z.read(i)) for i in z.infolist()]
            with zipfile.ZipFile(src, "w") as z:
                for info, data in entries:
                    if info.filename == "3D/Objects/object_1.model":
                        data = data.replace(b'<vertex x="0"', b'<vertex x="%s"' % bad.encode(), 1)
                    z.writestr(info, data)
            with self.assertRaises(threemf.ThreeMFError, msg=bad) as cm:
                threemf.read(src)
            self.assertEqual(cm.exception.code, "bad_mesh", bad)



class NonFiniteTransforms(Tmp):
    """Round 2: a NaN or infinite transform on a build item or a component put NaN into every mesh of the object."""

    def test_a_transform_that_is_not_finite_is_refused(self):
        for bad in ("NaN", "inf", "-inf", "1e999"):
            for where in ("item", "component"):
                src = fixtures.build(self.path("src.3mf"))
                with zipfile.ZipFile(src) as z:
                    entries = [(i, z.read(i)) for i in z.infolist()]
                with zipfile.ZipFile(src, "w") as z:
                    for info, data in entries:
                        if info.filename == MAIN:
                            text = data.decode()
                            tag = "<item " if where == "item" else "<component "
                            at = text.index('transform="', text.index(tag)) + len('transform="')
                            data = (text[:at] + bad + text[at + 1:]).encode()   # its first number
                        z.writestr(info, data)
                with self.assertRaises(threemf.ThreeMFError, msg=(bad, where)):
                    threemf.read(src)

    def test_the_matrix_readers_refuse_non_finite_numbers(self):
        for text in ("nan 0 0 0 1 0 0 0 1 0 0 0", "1 0 0 0 1 0 0 0 1 inf 0 0"):
            with self.assertRaises(ValueError, msg=text):
                g.from_3mf(text)
        with self.assertRaises(ValueError):
            g.from_config("1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 nan")


if __name__ == "__main__":
    unittest.main()
