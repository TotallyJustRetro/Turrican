import importlib.util
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PATCH = ROOT / "build-overrides" / "patch-genesis-widescreen-stream-trace.py"
spec = importlib.util.spec_from_file_location("stream_trace_wrapper", PATCH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class VdpTraceSamplingTests(unittest.TestCase):
    def test_renderer_sampling_and_file_local_counters_are_installed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "runtime").mkdir()
            vdp = root / "runtime" / "vdp.c"
            vdp.write_text(
                '#include "vdp.h"\n'
                "void draw_plane(void) { "
                "if ((frame <= 24 || (frame % 120) == 0) && plane_ok) {} }\n"
                "void vdp_render_line(void) { "
                "if ((frame <= 24 || (frame % 120) == 0) && line_ok) {} }\n",
                encoding="utf-8",
            )
            self.assertTrue(module._fix_generated_vdp_trace_sampling(root))
            updated = vdp.read_text(encoding="utf-8")
            self.assertNotIn("frame <= 24", updated)
            self.assertIn(
                "md_ws_trace_plane_count <= 24u || (md_ws_trace_plane_count % 120u) == 0u",
                updated,
            )
            self.assertIn(
                "md_ws_trace_composite_count <= 24u || (md_ws_trace_composite_count % 120u) == 0u",
                updated,
            )
            self.assertEqual(updated.count("static unsigned md_ws_trace_plane_count;"), 1)
            self.assertEqual(updated.count("static unsigned md_ws_trace_composite_count;"), 1)
            self.assertLess(
                updated.index("static unsigned md_ws_trace_plane_count;"),
                updated.index("void draw_plane"),
            )
            self.assertFalse(module._fix_generated_vdp_trace_sampling(root))
            self.assertEqual(vdp.read_text(encoding="utf-8"), updated)

    def test_existing_sampling_gates_still_get_the_missing_declarations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "runtime").mkdir()
            vdp = root / "runtime" / "vdp.c"
            vdp.write_text(
                '#include "vdp.h"\n'
                "void draw_plane(void) { "
                "if ((md_ws_trace_plane_count <= 24u || (md_ws_trace_plane_count % 120u) == 0u) && ok) {} }\n"
                "void vdp_render_line(void) { "
                "if ((md_ws_trace_composite_count <= 24u || (md_ws_trace_composite_count % 120u) == 0u) && ok) {} }\n",
                encoding="utf-8",
            )
            self.assertTrue(module._fix_generated_vdp_trace_sampling(root))
            updated = vdp.read_text(encoding="utf-8")
            self.assertEqual(updated.count("static unsigned md_ws_trace_plane_count;"), 1)
            self.assertEqual(updated.count("static unsigned md_ws_trace_composite_count;"), 1)
            self.assertFalse(module._fix_generated_vdp_trace_sampling(root))


if __name__ == "__main__":
    unittest.main(verbosity=2)
