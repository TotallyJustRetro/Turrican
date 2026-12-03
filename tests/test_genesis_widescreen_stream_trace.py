import base64
import gzip
import sys

_PAYLOAD = b"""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"""
_SOURCE = gzip.decompress(base64.b64decode(_PAYLOAD)).decode("utf-8")

_EXTRA_TESTS = r"""
class WidescreenStreamTraceGlobalStateTests(unittest.TestCase):
    def test_shared_trace_state_is_declared_in_generated_harness(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "runtime").mkdir()
            harness = root / "runtime" / "harness.c"
            harness.write_text(HARNESS, encoding="utf-8")
            module.patch_harness(harness)
            generated = harness.read_text(encoding="utf-8")
            required = (
                "static FILE *md_ws_stream_trace_file;",
                "static unsigned md_ws_trace_origin_count;",
                "static unsigned md_ws_trace_blob_count;",
                "static unsigned md_ws_trace_map_count;",
                "static unsigned md_ws_trace_dma_count;",
                "static unsigned md_ws_trace_composite_count;",
                "static unsigned md_ws_trace_plane_count;",
                "static uint32_t md_ws_trace_active_site;",
                "static uint32_t md_ws_trace_active_pc;",
            )
            for declaration in required:
                with self.subTest(declaration=declaration):
                    self.assertIn(declaration, generated)
"""
_SOURCE += _EXTRA_TESTS
exec(compile(_SOURCE, __file__, "exec"), globals())
