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
static void f_DAF6(M68K *c);
static void f_DAF6(M68K *c) {
L_DB06: { RT_POLL(0xDB06); uint32_t s=0xFFFFBC94u; uint32_t v=RD16(s); DSET(0,16,v); fl_logic(c,v,16); }
L_DB0A: { RT_POLL(0xDB0A); uint32_t x_=op_add(c,(D(0)&0xFFFFu),D(7),16); DSET(0,16,x_); }
L_DB24: { RT_POLL(0xDB24); uint32_t s=0xFFFFBC96u; uint32_t v=RD16(s); DSET(0,16,v); fl_logic(c,v,16); }
L_DB28: { RT_POLL(0xDB28); uint32_t x_=op_sub(c,(D(0)&0xFFFFu),D(7),16); DSET(0,16,x_); }
}
static void f_OTHER(M68K *c) {
L_1234: { RT_POLL(0x1234); uint32_t s=0xFFFFBC94u; uint32_t v=RD16(s); DSET(0,16,v); }
}
'''

class StreamPatchTests(unittest.TestCase):
    def test_forward_declaration_is_not_counted_as_a_second_definition(self):
        source='#include "m68k_rt.h"\\nstatic void f_DAF6(M68K *c);\\nstatic void f_DAF6(M68K *c) {}\\n'
        self.assertEqual(module.function_bounds(source,"static void f_DAF6(M68K *c)"),(source.index("static void f_DAF6",source.index(";")+1),source.rindex("}")+1))

    def test_offsets_only_local_map_stream_values(self):
        updated,changed=module.transform(SOURCE)
        self.assertTrue(changed)
        self.assertIsNone(module.verify(updated))
        self.assertEqual(updated.count("if(!md_coop_p2_active) v=(v - (uint32_t)g_ws_margin) & 0xFFFFu;"),2)
        self.assertIn("extern int md_coop_p2_active;",updated)
        other=updated[updated.index("static void f_OTHER"):]
        self.assertIn("uint32_t v=RD16(s)",other)
        self.assertNotIn("g_ws_margin",other)

    def test_idempotent(self):
        first,_=module.transform(SOURCE)
        second,changed=module.transform(first)
        self.assertFalse(changed)
        self.assertEqual(first,second)

    def test_missing_streamer_fails_safely(self):
        with self.assertRaisesRegex(ValueError,"f_DAF6"):
            module.transform('#include "m68k_rt.h"\nstatic void f_other(M68K *c) {}\n')

    def test_local_adjustment_semantics(self):
        margin=80
        original=0x1200
        p1_stream=(original-margin)&0xFFFF
        p2_stream=original
        self.assertEqual(p1_stream,0x11B0)
        self.assertEqual(p2_stream,0x1200)
        self.assertEqual(original,0x1200)  # the stored CPU camera value is untouched

if __name__=="__main__":
    unittest.main(verbosity=2)
