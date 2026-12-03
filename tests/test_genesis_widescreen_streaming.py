import importlib.util
import pathlib
import tempfile
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
PATCH=ROOT/"build-overrides"/"patch-genesis-widescreen-streaming.py"
spec=importlib.util.spec_from_file_location("stream_patch",PATCH)
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

SOURCE=r'''#include "m68k_rt.h"
static int g_dummy;
extern void noop(void);
static void f_DAF6(M68K *c);
static void f_DD0E(M68K *c);
static void f_DAF6(M68K *c) {
  uint32_t s=0xFFFFBC94u; uint32_t v=RD16(s); if(!md_coop_p2_active) v=(v - (uint32_t)g_ws_margin) & 0xFFFFu;
  uint32_t s2=0xFFFFBC96u; uint32_t v2=RD16(s2); if(!md_coop_p2_active) v2=(v2 - (uint32_t)g_ws_margin) & 0xFFFFu;
}
static void f_DD0E(M68K *c) {
L_DD0E: { RT_POLL(0xDD0E); uint32_t v=(D(0)&0xFFFFFFFFu); uint32_t r=((v&0x3FFu)&0xFFFFFFFFu); fl_logic(c,r,32); DSET(0,32,r); }
L_DD14: { RT_POLL(0xDD14); DSET(0,16,op_shift(c,0,0,D(0)&0xFFFFu,4,16)); }
L_DD20: { RT_POLL(0xDD20); /* source map pointer is derived from local D0 */ }
L_DD7A: { RT_POLL(0xDD7A); { f_6DE(c); return; } }
}
static void f_OTHER(M68K *c) {
 uint32_t v=(D(0)&0xFFFFFFFFu); uint32_t r=((v&0x3FFu)&0xFFFFFFFFu); fl_logic(c,r,32); DSET(0,32,r);
}
'''

class StreamPatchTests(unittest.TestCase):
    def test_offsets_level_map_origin_only_during_p1_execution(self):
        updated,changed=module.transform(SOURCE)
        self.assertTrue(changed)
        self.assertIsNone(module.verify(updated))
        fn=updated[updated.index("static void f_DD0E(M68K *c) {"):updated.index("\n}\n",updated.index("static void f_DD0E(M68K *c) {"))+2]
        self.assertIn("uint32_t map_margin=((uint32_t)g_ws_margin+15u)/16u;",fn)
        self.assertIn("if(!md_coop_p2_active && g_ws_margin>0)",fn)
        self.assertIn("r=(r-map_margin)&0x3FFu;",fn)
        self.assertIn("DSET(0,32,r);",fn)

    def test_both_sides_get_a_symmetric_margin(self):
        # The D0 source coordinate is the left origin for the full map region.
        # Moving this local origin left by ceil(margin/16) cells leaves the
        # expanded viewport's right edge inside the same prebuilt map region.
        self.assertEqual(module.margin_cells(80),5)
        self.assertEqual(module.margin_cells(112),7)
        self.assertEqual(module.margin_cells(0),0)
        self.assertEqual(module.margin_cells(81),6)

    def test_hscroll_table_values_are_not_shifted(self):
        updated,_=module.transform(SOURCE)
        f=updated[updated.index("static void f_DAF6(M68K *c) {"):updated.index("\n}\n",updated.index("static void f_DAF6(M68K *c) {"))+2]
        self.assertIn("uint32_t v=RD16(s);",f)
        self.assertIn("uint32_t v2=RD16(s2);",f)
        self.assertNotIn("g_ws_margin",f)

    def test_legacy_hscroll_migration_does_not_corrupt_following_map_function(self):
        updated,_=module.transform(SOURCE)
        start,end=module.function_bounds(updated,"static void f_DD0E(M68K *c)")
        fn=updated[start:end]
        self.assertTrue(fn.startswith("static void f_DD0E(M68K *c) {"))
        self.assertEqual(fn.count("DSET(0,32,r);"),1)
        tail=updated[end:]
        self.assertTrue(tail.lstrip().startswith("static void f_OTHER(M68K *c) {"))

    def test_other_game_routines_are_not_changed(self):
        updated,_=module.transform(SOURCE)
        other=updated[updated.index("static void f_OTHER"): ]
        self.assertNotIn("g_ws_margin",other)
        self.assertIn("uint32_t r=((v&0x3FFu)&0xFFFFFFFFu)",other)

    def test_generated_forward_declaration_is_not_counted_as_a_definition(self):
        source='#include "m68k_rt.h"\nstatic void f_DD0E(M68K *c);\nstatic void f_DD0E(M68K *c) {}\n'
        start,end=module.function_bounds(source,"static void f_DD0E(M68K *c)")
        self.assertEqual(source[start:start+len("static void f_DD0E(M68K *c) {")],"static void f_DD0E(M68K *c) {")
        self.assertEqual(source[end-1],"}")

    def test_idempotent(self):
        first,_=module.transform(SOURCE)
        second,changed=module.transform(first)
        self.assertFalse(changed)
        self.assertEqual(first,second)

    def test_unknown_source_fails_safely(self):
        with self.assertRaisesRegex(ValueError,"f_DD0E"):
            module.transform('#include "m68k_rt.h"\nstatic void f_OTHER(M68K *c) {}\n')

if __name__=="__main__":
    unittest.main(verbosity=2)
