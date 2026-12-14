"""What the page promises, what the copy contains, and what can actually run."""
import fixtures
import test_session_review
import threemf


class Schedule(test_session_review.Review):
    def test_ordinary_conflicting_and_nonprinting_plans_agree_with_the_file(self):
        for options, reason in (({}, None), ({"gcode_xml": fixtures.user_pause_xml(19.2, gcode="M117 custom")},
                                             "existing_gcode_at_layer"), ({"printable": [False]}, "not_printing")):
            with self.subTest(reason=reason):
                job = self.load(**options)["job"]
                plan = self.plan(job)
                self.assertEqual((plan["target_z"], plan["suppressed"]), (19.2, reason))
                self.assertEqual(plan["pause_z"], None if reason else 19.2)
                out = self.apply(job, [self.pocket()])
                self.assertEqual([p["top_z"] for p in out["pauses"]], [] if reason else [19.2])
                layers = threemf.read(out["path"]).layers
                self.assertEqual([l.top_z for l in layers if l.embedder], [] if reason else [19.2])
                if reason:
                    self.assertIn(reason, plan["warnings"])
                    self.assertIn(reason, out["warnings"])
                    self.assertEqual(out["suppressed"], [{"target_z": 19.2, "reason": reason}])
                if reason == "existing_gcode_at_layer":
                    self.assertEqual([l.gcode for l in layers], ["M117 custom"])

    def test_off_grid_command_is_preserved_without_assuming_the_host_rounds_it(self):
        job = self.load(gcode_xml=fixtures.user_pause_xml(19.25, gcode="M117 off grid"))["job"]
        out = self.apply(job, [self.pocket()])
        layers = threemf.read(out["path"]).layers
        self.assertEqual([(l.top_z, l.embedder) for l in layers], [(19.2, True), (19.25, False)])
        self.assertEqual(layers[1].gcode, "M117 off grid")

    def test_auto_fridge_skips_conflicting_pause_too(self):
        job = self.load(gcode_xml=fixtures.user_pause_xml(3.8, gcode="M117 custom"))["job"]
        row = self.s.auto_fridge({"job": job, "object": 0, "count": 1, "mode": "embedded",
                                  "preset": "magnet-disc-6x3", "cover": 0.4})["items"][0]
        self.assertEqual(row["plan"]["target_z"], 3.8)
        self.assertIsNone(row["plan"]["pause_z"])
        self.assertEqual(row["plan"]["suppressed"], "existing_gcode_at_layer")
        self.assertEqual(self.apply(job, [row["args"]])["pauses"], [])

    def test_idle_kept_pauses_stay_in_the_copy_without_instructions(self):
        for cfg in ({"print_sequence": "by object"}, {"machine_pause_gcode": ""}):
            project = self.applied_then(cfg)
            kept = project["existing"][0]
            self.assertEqual((kept["suppressed"], kept["pause_z"]), ("pause_will_not_run", None))
            out = self.apply(project["job"], [self.pocket(mode="open", point=[105, 105, 20])])
            self.assertEqual(out["pauses"], [])
            self.assertEqual(out["suppressed"], [{"target_z": 19.2, "reason": "pause_will_not_run"}])
            self.assertEqual([l.top_z for l in threemf.read(out["path"]).layers], [19.2])

    def test_refresh_only_when_the_owned_schedule_changes(self):
        for conflict in (False, True):
            with self.subTest(conflict=conflict):
                xml = fixtures.user_pause_xml(19.1, gcode="M117 custom") if conflict else None
                first = self.apply(self.load(gcode_xml=xml)["job"], [self.pocket()])
                unchanged = self.applied_load(first, {}, ())
                self.assertFalse(unchanged["refresh_pauses"])
                self.assertEqual(self.error(self.apply, unchanged["job"]), "bad_request")
                changed = self.applied_load(first, {"layer_height": "0.1", "initial_layer_print_height": "0.1"}, ())
                self.assertTrue(changed["refresh_pauses"])
                self.assertEqual(changed["existing"][0]["pause_z"], None if conflict else 19.1)
                out = self.apply(changed["job"])
                self.assertEqual((out["pockets"], out["removed"]), (0, 0))
                self.assertEqual([p["top_z"] for p in out["pauses"]], [] if conflict else [19.1])
                pkg = threemf.read(out["path"])
                self.assertEqual(len(pkg.embedder_parts()), 1)
                self.assertEqual([(l.top_z, l.embedder) for l in pkg.layers], [(19.1, not conflict)])
                if conflict:
                    self.assertEqual(pkg.layers[0].gcode, "M117 custom")
                self.assertFalse(self.applied_load(out, {}, ())["refresh_pauses"])
