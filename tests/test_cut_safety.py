"""Measure the actual exported cutters, including vents and rotation."""
import os

import fixtures
import test_session_review
import pocket
import threemf


class CutSafety(test_session_review.Review):
    def box(self, x, y, z):
        obj = {"name": "Tile", "parts": [fixtures.part("Tile", fixtures.box(x, y, z))]}
        return self.load_with(objects=[obj])["job"]

    def auto(self, job, **options):
        return self.s.auto_fridge({"job": job, "object": 0, "count": 2, "mode": "open",
                                   "preset": "magnet-disc-6x3", **options})

    def test_exported_rotated_and_vented_footprints_keep_the_wall(self):
        for x, y, options, count in (
            (45, 30, {"preset": "magnet-disc-20x3"}, 1),
            (17, 13, {"pocket_shape": "square", "spin": 45}, 1),
            (55, 32, {"preset": "magnet-disc-20x3"}, 2),
            (30, 18, {"pocket_shape": "rectangle", "preset": "magnet-block-10x5x2", "spin": 25}, 2),
        ):
            with self.subTest(options=options, x=x):
                job = self.box(x, y, 10)
                auto = self.auto(job, **options)
                self.assertEqual((auto["count"], auto["short"]), (count, count < 2))
                result = self.apply(job, [row["args"] for row in auto["items"]])
                pkg = threemf.read(result["path"])
                spans = []
                for part in pkg.objects[pkg.items[0].object_id].parts:
                    if part.subtype != "negative_part":
                        continue
                    pos, _ = pkg.plate_mesh(pkg.items[0], part)
                    for axis, extent in enumerate((x, y)):
                        self.assertGreaterEqual(min(pos[axis::3]), 100 + pocket.FRIDGE_WALL - 1e-4)
                        self.assertLessEqual(max(pos[axis::3]), 100 + extent - pocket.FRIDGE_WALL + 1e-4)
                    spans.append((min(pos[::3]), max(pos[::3])))
                self.assertEqual(len(spans), count)
                if count == 2:
                    left, right = sorted(spans)
                    self.assertGreaterEqual(right[0] - left[1], pocket.FRIDGE_WALL - 1e-4)

    def test_thin_tiles_never_silently_switch_mode_or_cut_through(self):
        self.assertEqual(self.error(self.auto, self.box(17, 12, 10), pocket_shape="square", spin=45), "no_fridge_spot")
        for mode in ("embedded", "open"):
            job = self.box(20, 20, 2)
            self.assertEqual(self.error(self.auto, job, mode=mode, count=1), "no_fridge_spot")
        row = self.pocket(mode="open", tri=0, point=[110, 110, 0])
        self.assertEqual(self.s.plan(dict(row, job=job))["blocked"]["code"], "breaks_surface")
        self.assertEqual(self.error(self.apply, job, [row]), "pocket_blocked")
        self.assertFalse(self.s.written)
        job = self.box(20, 20, 10)
        for mode in ("embedded", "open"):
            self.assertEqual(self.auto(job, mode=mode, count=1)["items"][0]["args"]["mode"], mode)

    def test_an_exact_pair_still_fits_after_translation_to_the_far_side_of_the_plate(self):
        # Two vented 7.4 mm cuts plus three 1.2 mm walls. Plate coordinates use float32.
        for x, width, expected in ((20, 18.4, 2), (150, 18.4, 2), (150, 18.399, 1)):
            with self.subTest(x=x, width=width):
                tile = {"name": "Tile", "parts": [fixtures.part("Tile", fixtures.box(width, 9.8, 8))]}
                job = self.load_with(objects=[tile], items=[(0, f"1 0 0 0 1 0 0 0 1 {x} 20 0")])["job"]
                auto = self.auto(job, pocket_shape="square")
                self.assertEqual(auto["count"], expected)
                self.assertEqual(self.apply(job, [r["args"] for r in auto["items"]])["pockets"], expected)

    def test_never_duplicate_an_insert_or_intersect_an_existing_hole(self):
        job = self.box(20, 20, 20)
        manual = self.pocket(tri=0, point=[110, 110, 0], cover=0.4)
        self.assertEqual(self.error(self.auto, job, count=1, mode="embedded", others=[manual]), "no_fridge_spot")
        duplicate = dict(manual, fridge=True)
        for pair in ([manual, duplicate], [duplicate, manual], [manual, manual]):
            self.assertEqual(self.error(self.apply, job, pair), "pocket_blocked")
        self.assertFalse(self.s.written)
        job = self.load(fixtures.multipart_with_negative)["job"]
        hole = self.pocket(point=[115, 110, 10])
        self.assertEqual(self.s.plan(dict(hole, job=job))["blocked"]["code"], "intersects_cut")
        self.assertEqual(self.error(self.apply, job, [hole]), "pocket_blocked")
        self.assertFalse(any(p.endswith(".3mf") for p in os.listdir(self.storage)))

    def test_retained_pocket_blocks_a_duplicate_until_removed(self):
        old = self.applied_then()
        row = self.pocket()
        part = old["existing"][0]["id"]
        self.assertEqual(self.plan(old["job"])["blocked"]["code"], "intersects_cut")
        self.assertEqual(self.error(self.apply, old["job"], [row]), "pocket_blocked")
        self.assertIsNone(self.plan(old["job"], remove=[part])["blocked"])
        result = self.apply(old["job"], [row], [part])
        self.assertEqual((result["removed"], result["pockets"]), (1, 1))

    def test_shared_instances_use_one_coordinate_frame(self):
        job = self.load(fixtures.two_instances)["job"]
        a = self.pocket(point=[70, 110, 20])
        b = self.pocket(object=1, point=[150, 110, 20])
        self.assertEqual(self.s.plan(dict(b, job=job, others=[a]))["blocked"]["code"], "intersects_cut")
        self.assertEqual(self.error(self.apply, job, [a, b]), "pocket_blocked")

    def test_shared_diagonal_of_a_through_hole_does_not_hide_the_cut(self):
        # The centre ray hits the diagonal shared by the two triangles on each cap.
        tile = {"name": "Tile", "parts": [fixtures.part("Tile", fixtures.box(22, 18, 10)),
                                         fixtures.part("Hole", fixtures.box(17, 11, 12, 2.5, 3.5, -1), "negative_part")]}
        items = [(0, "1 0 0 0 1 0 0 0 1 29 31 0"), (0, "0 1 0 -1 0 0 0 0 1 129 109 0")]
        job = self.load_with(objects=[tile], items=items)["job"]
        for mode in ("open", "embedded"):
            with self.subTest(mode=mode):
                row = self.pocket(tri=0, point=[40, 40, 0], mode=mode, cover=0.4, fridge=True)
                self.assertEqual(self.s.plan(dict(row, job=job))["blocked"], {"code": "intersects_cut", "detail": ""})
                self.assertEqual(self.error(self.apply, job, [row]), "pocket_blocked")
                self.assertEqual(self.error(self.auto, job, count=1, mode=mode), "no_fridge_spot")
        self.assertFalse(self.s.written)

    def test_open_depth_excludes_the_overshoot_and_auto_keeps_polarity(self):
        job = self.box(40, 30, 10)
        plan = self.plan(job, mode="open", point=[110, 110, 10])
        self.assertEqual(plan["depth"], 3.2)
        self.assertEqual(plan["size"][2], 4.2)
        for row in self.auto(job, polarity="S")["items"]:
            self.assertEqual((row["args"]["polarity"], row["plan"]["polarity"]), ("S", "S"))
