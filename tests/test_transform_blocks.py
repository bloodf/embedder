"""A cut needs the selected build item's inverse. Reading and deleting an existing cut do not."""
from pathlib import Path
from unittest.mock import patch

import test_session_review
import fixtures
import geometry
import pocket
import session
import threemf


FLAT = "1 0 0 0 1 0 0 0 0 100 100 20"
NORMAL = "1 0 0 0 1 0 0 0 1 100 100 0"
SCALED = "1.5 0 0 0 1.5 0 0 0 1.5 20 30 0"


class TransformBlocks(test_session_review.Review):
    def refused(self, fn, detail, *args):
        with self.assertRaises(session.SessionError) as cm:
            fn(*args)
        self.assertEqual((cm.exception.code, cm.exception.detail), ("pocket_blocked", detail))

    def no_output(self):
        self.assertEqual(list(Path(self.storage).iterdir()), [Path(self.storage, "jobs")])
        self.assertFalse(self.s.writing or self.s.job.applied or self.s.written or self.s.committed)

    def test_flat_item_stops_both_modes_before_geometry_or_preview(self):
        r = self.load(items=[(0, FLAT)])
        obj, = r["objects"]
        self.assertEqual(obj.get("blocked_for_both"), "invalid_transform")
        self.assertIsNone(obj["embedded_block"])
        self.assertTrue(self.s.mesh_chunk(dict(job=r["job"], object=0, part=0, kind="pos", i=0))["data"])
        with patch.object(pocket, "plan", side_effect=AssertionError("planned an invalid target")):
            for mode in ("embedded", "open"):
                for tri in (2, 10):   # the top survives, the side has collapsed
                    plan = self.plan(r["job"], tri=tri, mode=mode)
                    self.assertEqual(plan["blocked"]["code"], "invalid_transform")
                    self.assertIsNone(plan["preview"])
                    self.assertFalse({"pause_z", "revision", "transform"} & plan.keys())
        self.assertFalse(self.s.previews)
        self.no_output()

    def test_auto_reports_the_cause_even_when_no_face_survives(self):
        for transform in (FLAT, "0 0 0 0 0 0 0 0 0 100 100 20"):
            r = self.load(items=[(0, transform)])
            for obj in (0, "all"):
                for mode in ("embedded", "open"):
                    self.refused(self.s.auto_fridge, "invalid_transform",
                                 dict(job=r["job"], object=obj, mode=mode, count=1))
        self.assertFalse(self.s.previews)
        self.no_output()

    def test_apply_cannot_bypass_the_check_or_commit_part_of_a_batch(self):
        r = self.load(objects=[fixtures.cube_object(), fixtures.cube_object()], items=[(0, NORMAL), (1, FLAT)])
        source = Path(self.s.job.pkg.path)
        before = source.read_bytes()
        for mode in ("open", "embedded"):
            row = self.pocket(object=1, mode=mode)
            for bad in (row, dict(row, revision="old")):
                self.refused(self.apply, "pocket 2: invalid_transform", r["job"], [self.pocket(), bad])
                self.no_output()
        self.assertEqual(source.read_bytes(), before)
        self.assertEqual(self.apply(r["job"], [self.pocket()])["pockets"], 1)

    def test_auto_all_skips_only_the_bad_object_and_can_apply_the_other(self):
        r = self.load(objects=[fixtures.cube_object(), fixtures.cube_object()], items=[(0, FLAT), (1, NORMAL)])
        self.assertEqual([o.get("blocked_for_both") for o in r["objects"]], ["invalid_transform", None])
        self.assertIsNone(self.plan(r["job"], object=1, others=[self.pocket()])["blocked"])
        auto = self.s.auto_fridge(dict(job=r["job"], object="all", count=1))
        self.assertEqual((auto["count"], auto["short"]), (1, True))
        self.assertEqual(auto["skipped"], [dict(object=0, name="cube", code="pocket_blocked", detail="invalid_transform")])
        item, = auto["items"]
        self.assertEqual(item["args"]["object"], 1)
        out = self.apply(r["job"], [dict(item["args"], revision=item["plan"]["revision"])])
        pkg = threemf.read(out["path"])
        self.assertEqual([p.object_id for p in pkg.embedder_parts()], [r["objects"][1]["id"]])
        self.assertEqual(pkg.items, self.s.job.pkg.items)

    def test_writer_also_refuses_without_publishing(self):
        self.load(items=[(0, FLAT)])
        add = threemf.Addition("2", 0, "Embedder 6x3 magnet (open)", *geometry.cylinder_mesh(6, 3),
                              geometry.translation(110, 110, 17))
        with self.assertRaises(threemf.ThreeMFError) as cm:
            threemf.write(self.s.job.pkg, Path(self.storage, "out.3mf"), 1, [add])
        self.assertEqual(cm.exception.code, "invalid_transform")
        self.no_output()

    def test_a_flat_object_still_allows_removing_its_saved_cut(self):
        obj = fixtures.cube_object()
        obj["parts"].append(fixtures.part("Embedder 6x3 magnet (embedded)", fixtures.cylinder(3, 3), "negative_part"))
        r = self.load(objects=[obj], items=[(0, FLAT)])
        saved, = r["existing"]
        out = self.apply(r["job"], remove=[saved["id"]])
        self.assertEqual((out["removed"], out["pockets"]), (1, 0))
        self.assertFalse(threemf.read(out["path"]).embedder_parts())

    def test_incompatible_copies_and_compatible_copies_on_another_plate(self):
        r = self.load(items=[(0, NORMAL), (0, SCALED)])
        for obj in r["objects"]:
            self.assertEqual(obj.get("blocked_for_both"), "instances_differ")
            self.assertIsNone(obj["embedded_block"])
        for mode in ("open", "embedded"):
            self.assertEqual(self.plan(r["job"], mode=mode)["blocked"]["code"], "instances_differ")
            self.refused(self.s.auto_fridge, "instances_differ", dict(job=r["job"], object=0, mode=mode))
        r = self.load(fixtures.two_plates, plate=2)
        obj, = r["objects"]
        self.assertIsNone(obj.get("blocked_for_both"))
        self.assertEqual(obj["embedded_block"], "instances_other_plate")
        self.assertIsNone(self.plan(r["job"], mode="open")["blocked"])
        self.assertEqual(self.plan(r["job"])["blocked"]["code"], "instances_other_plate")

    def test_the_selected_item_needs_an_inverse_even_when_it_is_not_the_first_copy(self):
        for transforms in ((NORMAL, FLAT), (FLAT, NORMAL)):
            r = self.load(items=[(0, t) for t in transforms])
            for i, transform in enumerate(transforms):
                reason = "invalid_transform" if transform == FLAT else "instances_differ"
                self.assertEqual(r["objects"][i].get("blocked_for_both"), reason)
                for mode in ("embedded", "open"):
                    self.assertEqual(self.plan(r["job"], object=i, mode=mode)["blocked"]["code"], reason)
                    self.refused(self.s.auto_fridge, reason, dict(job=r["job"], object=i, mode=mode))
        self.no_output()

    def test_inverse_threshold_and_mirrors_follow_the_writer(self):
        for scale, reason in (("9e-13", "invalid_transform"), ("1e-12", None), ("-1.5", None)):
            r = self.load(items=[(0, f"{scale} 0 0 0 1 0 0 0 1 100 100 0")])
            self.assertEqual(r["objects"][0].get("blocked_for_both"), reason, scale)
