import importlib.util
import pathlib
import tempfile
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
PATCH=ROOT/"build-overrides"/"patch-genesis-widescreen-stream-trace.py"
spec=importlib.util.spec_from_file_location("stream_trace_patch",PATCH)
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

HARNESS=r'''#include "m68k_rt.h"
static long frame=0;
int g_ws_margin=0;
uint8_t bus_rd8(uint32_t a);
static void sound_init(void) {}
void md_boot(void) { sound_init(); }
'''

RECOMP=r'''#include "m68k_rt.h"
extern int g_ws_margin;
static void f_200(M68K *c) {
L_200: { RT_POLL(0x200); D(0)=0; }
}
static void f_507E(M68K *c) {
L_507E: { RT_POLL(0x507E); D(0)=(uint32_t)(int32_t)(int16_t)D(0); }
}
static void f_50EA(M68K *c) {
L_5108: { RT_POLL(0x5108); DSET(1,16,D(3)); }
}
static void f_518E(M68K *c) {
L_51AE: { RT_POLL(0x51AE); DSET(1,16,D(3)); }
}
'''

class WidescreenStreamTraceTests(unittest.TestCase):
    def make_project(self, root):
        (root/"runtime").mkdir()
        (root/"runtime"/"harness.c").write_text(HARNESS,encoding="utf-8")
        (root/"recomp_gen.c").write_text(RECOMP,encoding="utf-8")

    def test_installs_trace_helper_and_all_three_call_sites(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            self.make_project(root)
            self.assertTrue(module.patch_harness(root/"runtime"/"harness.c"))
            self.assertTrue(module.patch_recomp(root/"recomp_gen.c"))
            self.assertIsNone(module.verify(root))
            h=(root/"runtime"/"harness.c").read_text()
            c=(root/"recomp_gen.c").read_text()
            self.assertIn("MegaTurrican-ws-stream-trace.txt",h)
            self.assertIn("SDL_GetBasePath()",h)
            self.assertIn('getenv("MEGATURRICAN_CONFIG_DIR")',h)
            self.assertIn("SDL_ShowSimpleMessageBox",h)
            self.assertIn("md_ws_stream_trace(0x0200u,0,0,0,0,0,0,0,0,0);",h)
            self.assertNotIn('getenv("TEMP")',h)
            self.assertIn("BUF34=",h)
            self.assertIn("SRC[0:%u]",h)
            self.assertIn("md_ws_stream_trace(0x0200u",c)
            self.assertIn("md_ws_stream_trace(0x507Eu",c)
            self.assertIn("md_ws_stream_trace(0x50EAu",c)
            self.assertIn("md_ws_stream_trace(0x518Eu",c)

    def test_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            self.make_project(root)
            module.patch_harness(root/"runtime"/"harness.c")
            module.patch_recomp(root/"recomp_gen.c")
            h=(root/"runtime"/"harness.c").read_text()
            c=(root/"recomp_gen.c").read_text()
            self.assertFalse(module.patch_harness(root/"runtime"/"harness.c"))
            self.assertFalse(module.patch_recomp(root/"recomp_gen.c"))
            self.assertEqual(h,(root/"runtime"/"harness.c").read_text())
            self.assertEqual(c,(root/"recomp_gen.c").read_text())

    def test_missing_stream_update_function_fails_safely(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            self.make_project(root)
            missing=RECOMP.replace("static void f_50EA(M68K *c)", "static void f_9999(M68K *c)")
            (root/"recomp_gen.c").write_text(missing,encoding="utf-8")
            module.patch_harness(root/"runtime"/"harness.c")
            with self.assertRaisesRegex(ValueError,"f_50EA"):
                module.patch_recomp(root/"recomp_gen.c")

    def test_replaces_preexisting_temp_helper_with_executable_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            self.make_project(root)
            legacy=module.TRACE_HELPER.replace("SDL_GetBasePath()", 'getenv("TEMP")')
            with (root/"runtime"/"harness.c").open("a",encoding="utf-8") as f:
                f.write("\n"+legacy)
            self.assertTrue(module.patch_harness(root/"runtime"/"harness.c"))
            self.assertTrue(module.patch_recomp(root/"recomp_gen.c"))
            h=(root/"runtime"/"harness.c").read_text()
            self.assertIn("SDL_GetBasePath()",h)
            self.assertNotIn('getenv("TEMP")',h)
            self.assertIsNone(module.verify(root))

    def test_trace_is_guarded_to_known_sites_and_bounded(self):
        self.assertIn("counts[slot][wide] >= limit",module.TRACE_HELPER)
        self.assertIn("site == 0x0200u",module.TRACE_HELPER)
        self.assertIn("static unsigned counts[4][2]",module.TRACE_HELPER)
        self.assertIn("site == 0x50EAu",module.TRACE_HELPER)
        self.assertIn("site == 0x518Eu",module.TRACE_HELPER)
        self.assertIn("SDL_GetBasePath()",module.TRACE_HELPER)
        self.assertIn('getenv("MEGATURRICAN_CONFIG_DIR")',module.TRACE_HELPER)
        self.assertIn('wide ? "widescreen" : "native"',module.TRACE_HELPER)
        self.assertIn("fflush(trace_file)",module.TRACE_HELPER)
        self.assertIn("SDL_ShowSimpleMessageBox",module.TRACE_HELPER)

if __name__=="__main__":
    unittest.main(verbosity=2)
