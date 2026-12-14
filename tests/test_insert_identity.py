"""Re-read saved identities and compare every placement on the plate, including rotated copies."""
import zipfile

import fixtures
import test_session_review
import geometry
import presets
import threemf


class Inserts(test_session_review.Review):
    def tile(self, builder=fixtures.build, **kw):
        return self.load(builder, objects=[fixtures.cube_object(size=40, height=20)], **kw)["job"]

    def test_saved_names_do_not_define_kind_size_or_grouping(self):
        rows = [{"id": f"user-{d}", "name": "NFC card", "kind": "magnet", "shape": "disc", "d": d, "t": 3}
                for d in (7, 8)]
        self.store.update({"user_presets": rows})
        job = self.tile()
        args = [self.pocket(preset=r["id"], point=[110 + 15 * n, 110, 20]) for n, r in enumerate(rows)]
        for row, raw in zip(args, rows):
            self.assertEqual(self.s.plan(dict(row, job=job))["insert"], presets.parse_user(raw).as_dict())
        first = self.apply(job, args)
        pause = first["pauses"][0]
        self.assertEqual([(i["insert"]["d"], i["n"]) for i in pause["items"]], [(7, 1), (8, 1)])
        self.assertIn("7x3", pause["extra"])
        self.assertIn("8x3", pause["extra"])
        self.store.update({"user_presets": []})
        again = self.applied_load(first, {}, ())
        self.assertFalse(again["refresh_pauses"])
        self.assertEqual([e["insert"] for e in again["existing"]], [presets.parse_user(r).as_dict() for r in rows])
        self.assertEqual([e.label for e in threemf.read(first["path"]).embedder_parts()], ["NFC card"] * 2)

    def test_custom_nut_and_arbitrary_saved_name_roundtrip_without_spurious_polarity(self):
        user = {"id": "user-x /&é", "name": "Brass & <test> (S up)", "kind": "nut", "shape": "disc", "d": 7, "t": 3}
        self.store.update({"user_presets": [user]})
        rows = [self.pocket(preset=user["id"]), self.pocket(preset=None, point=[125, 110, 20], custom=user)]
        result = self.apply(self.tile(), rows)
        kept = self.applied_load(result, {}, ())["existing"]
        self.assertEqual([e["insert"]["id"] for e in kept], [user["id"], "custom"])
        self.assertEqual(kept[0]["label"], user["name"])
        self.assertTrue(all(e["insert"]["kind"] == "nut" and not e.get("polarity") for e in kept))

    def test_legacy_label_cannot_claim_a_card_that_would_never_fit(self):
        first = self.apply(self.load()["job"], [self.pocket()])
        job, path = self.s.new_job()
        with zipfile.ZipFile(first["path"]) as old, zipfile.ZipFile(path, "w") as new:
            for f in old.infolist():
                data = old.read(f)
                if f.filename == threemf.SETTINGS:
                    data = data.replace(b"Embedder 6x3 magnet", b"Embedder NFC card")
                new.writestr(f, data)
        previous = self.s.load(job, first["path"], 1, {})["existing"][0]
        self.assertEqual(previous["label"], "NFC card")
        self.assertEqual(previous["insert"]["kind"], "unknown")

    def test_open_and_embedded_polarities_survive_apply_reload_and_selected_removal(self):
        job = self.load()["job"]
        a = self.pocket(point=[105, 110, 20], mode="open", polarity="S")
        b = self.pocket(point=[115, 110, 20], polarity="N")
        out = self.apply(job, [a, b])
        expected = [("2:3", "cube", 105, "S", "open"), ("2:4", "cube", 115, "N", "embedded")]
        def describe(items):
            return [(e["id"], e["object_name"], e["point"][0], e["polarity"], e["mode"]) for e in items]
        self.assertEqual(describe(out["placements"]), expected)
        kept = self.applied_load(out, {}, ())
        self.assertEqual(describe(kept["existing"]), expected)
        updated = self.apply(kept["job"], remove=["2:4"])
        self.assertEqual(describe(updated["placements"]), expected[:1])
        self.assertEqual(updated["pauses"], [])

    def test_retained_near_far_and_pending_removal(self):
        for mode in ("open", "embedded"):
            job = self.tile()
            magnet = self.pocket(mode=mode)
            sticker = self.pocket(point=[121, 110, 20], preset="nfc-sticker-10")
            self.assertIn("nfc_near_magnet", self.s.plan(dict(sticker, job=job, others=[magnet]))["warnings"])
            first = self.apply(job, [magnet])
            again = self.applied_load(first, {}, ())
            job, old = again["job"], again["existing"][0]["id"]
            self.assertIn("nfc_near_magnet", self.s.plan(dict(sticker, job=job))["warnings"])
            far = dict(sticker, point=[132, 132, 20])
            self.assertNotIn("nfc_near_magnet", self.s.plan(dict(far, job=job))["warnings"])
            self.assertNotIn("nfc_near_magnet", self.s.plan(dict(sticker, job=job, remove=[old]))["warnings"])
            self.assertIn("nfc_near_magnet", self.apply(job, [sticker])["warnings"])
            job = self.applied_load(first, {}, ())["job"]
            self.assertNotIn("nfc_near_magnet", self.apply(job, [sticker], [old])["warnings"])

    def test_shared_instance_previews_and_warnings_use_printed_positions(self):
        job = self.tile(fixtures.two_instances)
        a = self.pocket(point=[70, 110, 20], polarity="S")
        b = self.pocket(object=1, point=[150, 121, 20], preset="nfc-sticker-10")
        plan = self.s.plan(dict(b, job=job, others=[a]))
        self.assertIsNone(plan["blocked"])
        self.assertIn("nfc_near_magnet", plan["warnings"])
        result = self.apply(job, [a, b])
        self.assertIn("nfc_near_magnet", result["warnings"])
        matrix = plan["instances"][0]["matrix"]
        self.assertEqual(plan["instances"][0]["object"], 0)
        pkg = threemf.read(result["path"])
        pos, idx = pkg.plate_mesh(pkg.items[0], pkg.objects[pkg.items[0].object_id].parts[-1])
        preview = plan["preview"]["positions"]
        projected = [v for i in range(0, len(preview), 3) for v in geometry.apply(matrix, preview[i:i + 3])]
        self.assertEqual(plan["preview"]["indices"], list(idx))
        self.assertEqual(len(projected), len(pos))
        self.assertLess(max(abs(a - b) for a, b in zip(projected, pos)), 0.0001)
        self.assertEqual([(r["object"], r["point"][:2]) for r in result["placements"]],
                         [(0, [70, 110]), (1, [150, 110]), (0, [81, 110]), (1, [150, 121])])
        for printable, warned in (([False, True], True), ([False, False], False)):
            job = self.tile(fixtures.two_instances, printable=printable)
            result = self.apply(job, [a, b])
            self.assertEqual("nfc_near_magnet" in result["warnings"], warned)
            self.assertEqual(len(result["placements"]), sum(printable) * 2)

    def test_auto_uses_retained_nfc_and_skips_pending_removals(self):
        job = self.tile()
        sticker = self.pocket(point=[131, 120, 0], tri=0, preset="nfc-sticker-10", mode="open")
        out = self.apply(job, [sticker])
        project = self.applied_load(out, {}, ())
        for removed in ([], [project["existing"][0]["id"]]):
            auto = self.s.auto_fridge({"job": project["job"], "object": 0, "count": 1, "mode": "open",
                                       "preset": "magnet-disc-6x3", "remove": removed, "polarity": "S"})
            self.assertEqual("nfc_near_magnet" in auto["items"][0]["plan"]["warnings"], not removed)
