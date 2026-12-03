import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PATCH = ROOT / "build-overrides" / "patch-local-coop-runtime.py"


class LocalCoopCollisionTraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = PATCH.read_text(encoding="utf-8")

    def test_primary_player_floor_trace_captures_branch_and_map_state(self):
        self.assertIn("void md_coop_trace_primary_floor(const char *stage, M68K *cpu)", self.source)
        self.assertIn('"event=p1-floor seq=%u stage=%s', self.source)
        self.assertIn("md_coop_trace_primary_floor", self.source)
        self.assertIn("f24f2-optional-branch", self.source)
        self.assertIn("f3650-enter", self.source)
        self.assertIn("f3650-exit", self.source)
        self.assertIn("F226=", self.source)
        self.assertIn("CC=%u%u%u%u", self.source)

    def test_p2_floor_trace_has_no_old_360_frame_cutoff(self):
        start = self.source.index("void md_coop_p2_trace_floor(")
        end = self.source.index("/* Capture the actual BD20 writes", start)
        floor = self.source[start:end]
        self.assertNotIn("md_coop_p2_frame_count > 360u", floor)
        self.assertIn("md_coop_p2_floor_trace_records >= 24000u", floor)

    def test_late_ground_and_floor_branch_traces_are_bounded(self):
        self.assertIn("md_coop_p2_ground_trace_records >= 14000u", self.source)
        self.assertIn("(md_coop_p2_frame_count % 16u) != 0u", self.source)
        self.assertIn('strcmp(stage, "f24f2-optional-branch") != 0', self.source)
        self.assertIn("md_coop_p2_motion_trace_records >= 14000u", self.source)

    def test_primary_trace_prototype_is_added_even_to_prepatched_headers(self):
        self.assertIn('if "void md_coop_trace_primary_floor(const char *stage, M68K *cpu);" not in header:', self.source)
        self.assertIn("P1 floor trace", self.source)

    def test_diagnostics_do_not_override_native_collision_branch(self):
        self.assertIn('if(cond(c,7)) goto L_2508;', self.source)
        self.assertNotIn('if(cond(c,7) && !md_coop_p2_active) goto L_2508;', self.source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
