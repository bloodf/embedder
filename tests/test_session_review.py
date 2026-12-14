"""Session behaviour from the 2026-12-13 review: per-object raft, blocks on kept pockets before Apply, pauses that will
never run, fridge spacing, planning cost, and Apply guards."""

import math
import os
import shutil
import sys
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_session import Base, TOP_TRI  # noqa: E402

import fixtures  # noqa: E402
import pocket  # noqa: E402
import session  # noqa: E402
import threemf  # noqa: E402


def object_meta(path, key, value, nth=1):
    """Set <metadata key=... value=...> on the nth object of model_settings.config."""
    with zipfile.ZipFile(path) as z:
        files = {i.filename: z.read(i) for i in z.infolist()}
    ms = files["Metadata/model_settings.config"].decode("utf-8")
    anchor = '<metadata key="extruder" value="1"/>'
    at = -1
    for _ in range(nth):
        at = ms.index(anchor, at + 1)
    at += len(anchor)
    ms = ms[:at] + '\n    <metadata key="%s" value="%s"/>' % (key, value) + ms[at:]
    files["Metadata/model_settings.config"] = ms.encode("utf-8")
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)


def project_settings(**over):
    return {**fixtures.SETTINGS, **over}


class Review(Base):
    def pocket(self, **kw):
        args = {"object": 0, "part": 0, "tri": TOP_TRI, "point": [110, 110, 20], "preset": "magnet-disc-6x3", "mode": "embedded"}
        args.update(kw)
        return args

    def apply(self, job, pockets=(), remove=()):
        return self.s.apply({"job": job, "pockets": list(pockets), "remove": list(remove)})

    def load_with(self, settings=None, meta=(), builder=fixtures.build, path="/projects/My Part.3mf", **kw):
        job_id, source = self.s.new_job()
        builder(source, settings=settings, **kw)
        for nth, key, value in meta:
            object_meta(source, key, value, nth)
        return self.s.load(job_id, path, 1, {})

    def applied_then(self, settings=None, meta=(), patch=None):
        """A copy with one embedded 6x3 magnet, loaded again with other project settings or object metadata;
        patch: (target, name, value) in place while it loads."""
        first = self.apply(self.load()["job"], [self.pocket()])
        if patch:
            with mock.patch.object(*patch):
                return self.applied_load(first, settings, meta)
        return self.applied_load(first, settings, meta)

    def applied_load(self, first, settings, meta):
        job_id, source = self.s.new_job()
        shutil.copyfile(first["path"], source)
        if settings is not None:
            import json
            with zipfile.ZipFile(source) as z:
                files = {i.filename: z.read(i) for i in z.infolist()}
            files[threemf.PROJECT] = json.dumps({**json.loads(files[threemf.PROJECT]), **settings}).encode("utf-8")
            with zipfile.ZipFile(source, "w") as z:
                for name, data in files.items():
                    z.writestr(name, data)
        for nth, key, value in meta:
            object_meta(source, key, value, nth)
        return self.s.load(job_id, first["path"], 1, {})


class ObjectRaft(Review):
    """EMB-002: raft_layers is a per-object option in OrcaSlicer (Slicing.cpp reads the object's value)."""

    def test_an_object_raft_of_zero_lifts_the_project_raft(self):
        r = self.load_with(project_settings(raft_layers="2"), meta=[(1, "raft_layers", "0")])
        self.assertEqual(r["blocks"], [])
        self.assertIsNone(r["objects"][0]["embedded_block"])
        self.assertIsNone(self.plan(r["job"])["blocked"])

    def test_a_kept_pocket_on_an_object_with_raft_zero_applies(self):
        r = self.applied_then({"raft_layers": "2"}, meta=[(1, "raft_layers", "0")])
        out = self.apply(r["job"], [self.pocket(mode="open", point=[105, 105, 20])])
        self.assertEqual([p["top_z"] for p in out["pauses"]], [19.2])

    def test_project_raft_without_an_object_value_still_blocks(self):
        r = self.load_with(project_settings(raft_layers="2"))
        self.assertEqual(r["blocks"], ["raft"])
        self.assertEqual(r["objects"][0]["embedded_block"], "raft")

    def test_the_plate_banner_names_the_raft_only_when_every_object_has_one(self):
        objs = [fixtures.cube_object("a"), fixtures.cube_object("b")]
        items = [(0, "1 0 0 0 1 0 0 0 1 60 100 0"), (1, "1 0 0 0 1 0 0 0 1 160 100 0")]
        r = self.load_with(project_settings(raft_layers="2"), meta=[(1, "raft_layers", "0")], objects=objs, items=items)
        self.assertEqual(r["blocks"], [])
        self.assertEqual([o["embedded_block"] for o in r["objects"]], [None, "raft"])
        r = self.load_with(project_settings(raft_layers="0"), meta=[(1, "raft_layers", "3"), (2, "raft_layers", "1")],
                           objects=objs, items=items)
        self.assertEqual(r["blocks"], ["raft"])


class KeptRows(Review):
    """EMB-001: a kept embedded pocket that blocks Apply says so on its row at load."""

    def test_rows_carry_the_block_before_apply(self):
        r = self.applied_then()
        self.assertEqual([x["block"] for x in r["existing"]], [None])
        r = self.applied_then({"raft_layers": "2"})
        self.assertEqual([x["block"] for x in r["existing"]], ["raft"])
        r = self.applied_then(meta=[(1, "raft_layers", "2")])
        self.assertEqual([x["block"] for x in r["existing"]], ["raft"])
        r = self.applied_then(patch=(threemf.Package, "instances_rigid", lambda *a: False))
        self.assertEqual([x["block"] for x in r["existing"]], ["instances_differ"])
        r = self.applied_then(patch=(threemf.Package, "variable_layers", lambda *a: True))
        self.assertEqual([x["block"] for x in r["existing"]], ["variable_layer_height"])

    def test_an_open_row_is_never_blocked(self):
        first = self.apply(self.load()["job"], [self.pocket(mode="open")])
        job_id, source = self.s.new_job()
        shutil.copyfile(first["path"], source)
        r = self.s.load(job_id, first["path"], 1, {"raft_layers": "2"})
        self.assertEqual([(x["mode"], x["block"]) for x in r["existing"]], [("open", None)])


class PauseWillNotRun(Review):
    """EMB-003: a kept pause under By object or without pause G-code is written but never runs: say so."""

    def test_by_object_and_no_pause_gcode_warn(self):
        for settings in ({"print_sequence": "by object"}, {"machine_pause_gcode": ""}):
            r = self.applied_then(settings)
            out = self.apply(r["job"], [self.pocket(mode="open", point=[105, 105, 20])])
            self.assertIn("pause_will_not_run", out["warnings"], settings)

    def test_by_layer_does_not_warn(self):
        r = self.applied_then()
        out = self.apply(r["job"], [self.pocket(mode="open", point=[105, 105, 20])])
        self.assertNotIn("pause_will_not_run", out["warnings"])

    def test_no_kept_pause_no_warning(self):
        r = self.load_with(project_settings(print_sequence="by object"))
        out = self.apply(r["job"], [self.pocket(mode="open")])
        self.assertNotIn("pause_will_not_run", out["warnings"])


class FridgeSpacing(Review):
    """EMB-004: a fixed count never stacks or overlaps pockets on a small base."""

    def test_counts_on_small_bases_keep_pockets_apart(self):
        insert = session.presets.find("magnet-disc-6x2")
        gap = 2 * (0.5 * max(insert.l, insert.w) + self.store.effective()["xy_clearance"])
        for size in (8.8, 10, 12, 14, 20):
            r = self.load_with(objects=[fixtures.cube_object("a", size=size)])
            for count in (2, 4):
                if size < 2 * pocket.FRIDGE_WALL + gap / math.cos(math.pi / 6):
                    self.assertEqual(self.error(self.s.auto_fridge, {"job": r["job"], "object": 0, "count": count,
                                                                    "preset": "magnet-disc-6x2"}), "no_fridge_spot")
                    continue
                res = self.s.auto_fridge({"job": r["job"], "object": 0, "count": count, "preset": "magnet-disc-6x2"})
                pts = [it["plan"]["point"] for it in res["items"]]
                for i in range(len(pts)):
                    for j in range(i):
                        d = math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1])
                        self.assertGreaterEqual(d, gap - 1e-6, (size, count, pts))
                self.assertEqual(res["short"], len(pts) < count, (size, count))
                if size == 20:
                    self.assertEqual(len(pts), count)

    def test_fewer_pockets_than_asked_stay_centred_on_the_base(self):
        for sx, sy in ((12, 12), (14, 14), (20, 12), (14, 30)):
            obj = {"name": "a", "parts": [fixtures.part("a", fixtures.box(sx, sy, 10))]}
            r = self.load_with(objects=[obj])
            for count in (2, 4):
                res = self.s.auto_fridge({"job": r["job"], "object": 0, "count": count, "preset": "magnet-disc-6x2"})
                pts = [it["plan"]["point"] for it in res["items"]]
                mx, my = (sum(p[k] for p in pts) / len(pts) for k in (0, 1))
                self.assertAlmostEqual(mx, 100 + sx / 2, delta=0.05, msg=(sx, sy, count, pts))
                self.assertAlmostEqual(my, 100 + sy / 2, delta=0.05, msg=(sx, sy, count, pts))


class PlanCost(Review):
    """EMB-007: other pockets are planned only for their place and size, never scanned against the mesh."""

    def test_others_skip_the_surface_scan(self):
        r = self.load()
        others = [self.pocket(point=[103 + 2 * k, 103, 20]) for k in range(4)]
        with mock.patch.object(pocket, "breaks_surface", wraps=pocket.breaks_surface) as scan:
            self.plan(r["job"], others=others)
        self.assertEqual(scan.call_count, 1)

    def test_fridge_others_are_planned_once(self):
        r = self.load()
        others = [self.pocket(point=[103 + 2 * k, 103, 20], fridge=True) for k in range(3)]
        with mock.patch.object(session.Session, "_request", wraps=self.s._request) as req:
            self.plan(r["job"], others=others, fridge=True)
        self.assertEqual(req.call_count, 4)


class ApplyGuards(Review):
    """EMB-018."""

    def test_an_apply_with_nothing_to_do_is_refused(self):
        r = self.load()
        self.assertEqual(self.error(self.apply, r["job"]), "bad_request")
        self.assertEqual(os.listdir(self.storage), ["jobs"])

    def test_a_repeated_removal_counts_once(self):
        first = self.apply(self.load()["job"], [self.pocket(mode="open")])
        job_id, source = self.s.new_job()
        shutil.copyfile(first["path"], source)
        r = self.s.load(job_id, first["path"], 1, {})
        rid = r["existing"][0]["id"]
        self.assertEqual(self.apply(r["job"], remove=[rid, rid])["removed"], 1)

    def test_a_copy_parked_off_every_plate_does_not_block(self):
        for plates in (1, 2):
            r = self.load_with(items=[(0, "1 0 0 0 1 0 0 0 1 100 100 0"), (0, "1 0 0 0 1 0 0 0 1 1000 1000 0")],
                               plates=plates, plate_items=[[0]] + [[]] * (plates - 1))
            self.assertEqual(len(r["objects"]), 1)
            self.assertIsNone(r["objects"][0]["embedded_block"])
            self.assertEqual(self.plan(r["job"])["copies"], 1)
            result = self.apply(r["job"], [self.pocket()])
            self.assertEqual(result["pauses"][0]["items"][0]["n"], 1)


class PresetNames(Review):
    """EMB-009: a control character in a preset name never reaches the XML."""

    def test_an_applied_copy_with_a_control_character_in_the_name_reads_back(self):
        raw = {"id": "user-bad", "name": "bad\x01name\x7f", "kind": "magnet", "shape": "disc", "d": 6, "t": 3}
        base = self.store.effective
        self.s.settings_fn = lambda: {**base(), "user_presets": [raw]}
        out = self.apply(self.load()["job"], [self.pocket(preset="user-bad")])
        self.assertEqual([e.label for e in threemf.read(out["path"]).embedder_parts()], ["badname"])


if __name__ == "__main__":
    unittest.main()
