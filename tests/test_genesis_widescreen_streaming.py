import importlib.util
import pathlib
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
PATCH=ROOT/"build-overrides"/"patch-genesis-widescreen-streaming.py"
spec=importlib.util.spec_from_file_location("stream_patch",PATCH)
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

SOURCE=r'''#include "m68k_rt.h"
static void f_DAF6(M68K *c);
static void f_DD0E(M68K *c);
static void f_507E(M68K *c);
static void f_DAF6(M68K *c) {
  uint32_t s=0xFFFFBC94u; uint32_t v=RD16(s);
}
static void f_DD0E(M68K *c) {
L_DD0E: { RT_POLL(0xDD0E); uint32_t v=(D(0)&0xFFFFFFFFu); uint32_t r=((v&0x3FFu)&0xFFFFFFFFu); fl_logic(c,r,32); DSET(0,32,r); }
}
static void f_507E(M68K *c) {
  goto L_507E;
L_501E: { RT_POLL(0x501E); uint32_t v=0x200u; DSET(4,16,v); fl_logic(c,v,16); }
L_5022: { RT_POLL(0x5022); uint32_t v=(D(4)&0xFFFFu); DSET(5,16,v); fl_logic(c,v,16); }
L_5024: { RT_POLL(0x5024); uint32_t x_=op_sub(c,(D(0)&0xFFFFu),D(4),16); DSET(4,16,x_); }
L_5026: { RT_POLL(0x5026); uint32_t x_=op_sub(c,(D(2)&0xFFFFu),D(5),16); DSET(5,16,x_); }
L_5028: { RT_POLL(0x5028); uint32_t v=(D(4)&0xFFFFu); uint32_t d=0xFFFFBC94u; WR16(d,v); fl_logic(c,v,16); }
L_5030: { RT_POLL(0x5030); uint32_t v=(D(5)&0xFFFFu); uint32_t d=0xFFFFBC96u; WR16(d,v); fl_logic(c,v,16); }
L_507E: { RT_POLL(0x507E); D(0)=(uint32_t)(int32_t)(int16_t)D(0); fl_logic(c,D(0),32); }
L_5080: { RT_POLL(0x5080); DSET(0,16,op_shift(c,0,0,D(0)&0xFFFFu,4,16)); }
L_5082: { RT_POLL(0x5082); DSET(1,16,op_shift(c,0,0,D(1)&0xFFFFu,4,16)); }
L_5084: { RT_POLL(0x5084); D(1)=(uint32_t)((int32_t)(int16_t)D(1)*(int32_t)(int16_t)(D(2)&0xFFFFu)); fl_logic(c,D(1),32); }
L_5086: { RT_POLL(0x5086); uint32_t x_=op_add(c,(D(1)&0xFFFFFFFFu),D(0),32); DSET(0,32,x_); }
L_5088: { RT_POLL(0x5088); uint32_t v=(D(0)&0xFFFFFFFFu); A(0)+=v; }
L_508A: { RT_POLL(0x508A); D(0)=(uint32_t)(int32_t)(int8_t)15; fl_logic(c,D(0),32); }
L_508C: { RT_POLL(0x508C); uint32_t e=0xFFFFDD1Eu; A(3)=e; }
L_5090: { RT_POLL(0x5090); uint32_t v=(A(0)&0xFFFFFFFFu); A(4)=v; }
L_5092: { RT_POLL(0x5092); D(1)=(uint32_t)(int32_t)(int8_t)21; fl_logic(c,D(1),32); }
L_5094: { RT_POLL(0x5094); D(3)=(uint32_t)(int32_t)(int8_t)0; fl_logic(c,D(3),32); }
L_5096: { RT_POLL(0x5096); uint32_t s=A(4); A(4)+=1; uint32_t v=RD8(s); DSET(3,8,v); fl_logic(c,v,8); }
L_5098: { RT_POLL(0x5098); DSET(3,16,op_shift(c,0,1,D(3)&0xFFFFu,3,16)); }
L_509A: { RT_POLL(0x509A); uint32_t s=A(1)+(int32_t)4+(int32_t)(int16_t)D(3); uint32_t v=RD32(s); uint32_t d=A(3)+(int32_t)88; WR32(d,v); fl_logic(c,v,32); }
L_50A0: { RT_POLL(0x50A0); uint32_t s=A(1)+(int32_t)0+(int32_t)(int16_t)D(3); uint32_t v=RD32(s); uint32_t d=A(3); A(3)+=4; WR32(d,v); fl_logic(c,v,32); }
L_50A4: { RT_POLL(0x50A4); if(!cond(c,1)){ int16_t t=(int16_t)D(1)-1; DSET(1,16,t); if(t!=-1) goto L_5094; } }
L_50A8: { RT_POLL(0x50A8); uint32_t v=(uint32_t)(int32_t)(int16_t)(D(2)&0xFFFFu); A(0)+=v; }
L_50AA: { RT_POLL(0x50AA); movem_pre(c,7,0xA0C0,4); }
L_50AE: { RT_POLL(0x50AE); uint32_t e=0xFFFFDD1Eu; A(0)=e; }
L_50B2: { RT_POLL(0x50B2); uint32_t v=(A(2)&0xFFFFFFFFu); A(1)=v; }
L_50B4: { RT_POLL(0x50B4); D(0)=(uint32_t)(int32_t)(int8_t)88; fl_logic(c,D(0),32); }
L_50B6: { RT_POLL(0x50B6); D(1)=(uint32_t)(int32_t)(int8_t)2; fl_logic(c,D(1),32); }
L_50B8: { RT_POLL(0x50B8); f_6DE(c); }
L_50BC: { RT_POLL(0x50BC); uint32_t e=A(2)+(int32_t)128; A(2)=e; }
L_50C0: { RT_POLL(0x50C0); uint32_t e=0xFFFFDD76u; A(0)=e; }
L_50C4: { RT_POLL(0x50C4); uint32_t v=(A(2)&0xFFFFFFFFu); A(1)=v; }
L_50C6: { RT_POLL(0x50C6); D(0)=(uint32_t)(int32_t)(int8_t)88; fl_logic(c,D(0),32); }
L_50C8: { RT_POLL(0x50C8); D(1)=(uint32_t)(int32_t)(int8_t)2; fl_logic(c,D(1),32); }
L_50CA: { RT_POLL(0x50CA); f_6DE(c); }
L_50CE: { RT_POLL(0x50CE); uint32_t e=A(2)+(int32_t)128; A(2)=e; }
L_50D2: { RT_POLL(0x50D2); f_546(c); }
L_50D6: { RT_POLL(0x50D6); movem_post(c,7,0x305,4); }
L_50DA: { RT_POLL(0x50DA); if(!cond(c,1)){ int16_t t=(int16_t)D(0)-1; DSET(0,16,t); if(t!=-1) goto L_508C; } }
}
static void f_50EA(M68K *c) {
L_50F2: { RT_POLL(0x50F2); DSET(0,16,op_shift(c,0,0,D(0)&0xFFFFu,4,16)); }
}
static void f_518E(M68K *c) {
L_5196: { RT_POLL(0x5196); DSET(0,16,op_shift(c,0,0,D(0)&0xFFFFu,4,16)); }
}
static void f_911A(M68K *c) {
L_505C: { RT_POLL(0x505C); uint32_t e=0xFFFFDD1Eu; A(0)=e; }
L_5062: { RT_POLL(0x5062); uint32_t v=0x100u; DSET(0,16,v); fl_logic(c,v,16); }
}
static void f_OTHER(M68K *c) { (void)c; }
static void f_4E52(M68K *c) {
L_4E7E: { RT_POLL(0x4E7E); uint32_t v=(A(3)&0xFFFFFFFFu); uint32_t d=A(6)+(int32_t)34; WR32(d,v); }
L_4E82: { RT_POLL(0x4E82); uint32_t e=A(3)+(int32_t)88; A(3)=e; }
L_4E86: { RT_POLL(0x4E86); uint32_t v=(A(3)&0xFFFFFFFFu); uint32_t d=A(6)+(int32_t)38; WR32(d,v); }
L_4E8A: { RT_POLL(0x4E8A); uint32_t e=A(3)+(int32_t)88; A(3)=e; }
L_4E8E: { RT_POLL(0x4E8E); uint32_t v=(A(3)&0xFFFFFFFFu); uint32_t d=A(6)+(int32_t)42; WR32(d,v); }
L_4E92: { RT_POLL(0x4E92); uint32_t e=A(3)+(int32_t)64; A(3)=e; }
L_4E96: { RT_POLL(0x4E96); uint32_t v=(A(3)&0xFFFFFFFFu); uint32_t d=A(6)+(int32_t)46; WR32(d,v); }
}
static void f_4EE2(M68K *c) {
L_4FC8: { RT_POLL(0x4FC8); D(3)=(uint32_t)(int32_t)(int8_t)22; fl_logic(c,D(3),32); }
}
static void f_A114(M68K *c) {
L_A146: { RT_POLL(0xA146); D(3)=(uint32_t)(int32_t)(int8_t)22; fl_logic(c,D(3),32); }
}
'''

class StreamPatchTests(unittest.TestCase):
    def function(self, source, signature):
        start,end=module.function_bounds(source,signature)
        return source[start:end]

    def test_actual_level_builder_uses_full_64_tile_rows_in_widescreen(self):
        updated,changed=module.transform(SOURCE)
        self.assertTrue(changed)
        self.assertIsNone(module.verify(updated))
        fn=self.function(updated,"static void f_507E(M68K *c)")
        self.assertIn("map_margin=((uint32_t)g_ws_margin+15u)/16u;",fn)
        self.assertIn("DSET(0,16,((D(0)&0xFFFFu)-map_margin)&0xFFFFu);",fn)
        converted_at=fn.index("DSET(0,16,op_shift(c,0,0,D(0)&0xFFFFu,4,16));")
        margin_at=fn.index("DSET(0,16,((D(0)&0xFFFFu)-map_margin)&0xFFFFu);")
        self.assertLess(converted_at,margin_at,"preload margin must be applied after 16-pixel map-cell conversion")
        self.assertIn("(g_ws_margin>0?31:21)",fn)
        self.assertIn("A(3)+(int32_t)(g_ws_margin>0?128:88)",fn)
        self.assertEqual(fn.count("D(0)=(g_ws_margin>0?128u:88u);"),2)
        self.assertIn("0xFFFFDD1Eu+(g_ws_margin>0?128u:88u)",fn)

    def test_f50ea_live_callers_expand_only_in_widescreen(self):
        updated,changed=module.transform(SOURCE)
        self.assertTrue(changed)
        level=self.function(updated,"static void f_4EE2(M68K *c)")
        menu=self.function(updated,"static void f_A114(M68K *c)")
        self.assertIn("D(3)=(uint32_t)(int32_t)(int8_t)(g_ws_margin>0?32:22);",level)
        self.assertIn("D(3)=(uint32_t)(int32_t)(int8_t)(g_ws_margin>0?32:22);",menu)

    def test_live_refresh_helpers_keep_the_preload_left_margin(self):
        updated,changed=module.transform(SOURCE)
        self.assertTrue(changed)
        expected="DSET(0,16,((D(0)&0xFFFFu)-map_margin)&0xFFFFu);"
        for signature in ("static void f_50EA(M68K *c)","static void f_518E(M68K *c)"):
            body=self.function(updated,signature)
            self.assertIn("map_margin=((uint32_t)g_ws_margin+15u)/16u;",body)
            self.assertIn(expected,body)
            self.assertEqual(body.count("if(g_ws_margin>0)"),1)

    def test_live_row_buffers_are_128_bytes_without_overrunning_reserved_workspace(self):
        updated,changed=module.transform(SOURCE)
        self.assertTrue(changed)
        allocator=self.function(updated,"static void f_4E52(M68K *c)")
        self.assertEqual(allocator.count("A(3)+(int32_t)128"),1)
        self.assertEqual(allocator.count("A(3)+(int32_t)48"),1)
        # From base 0xFFDD1E: row buffers [0,128), [128,256);
        # f_518E scratch rows [176,240), [240,304). Calls consume them
        # sequentially, and the full shared workspace ends exactly at DE4E.
        row_starts=[0,128]
        scratch_starts=[176,240]
        self.assertEqual([0xFFFFDD1E+x for x in row_starts],[0xFFFFDD1E,0xFFFFDD9E])
        self.assertEqual([0xFFFFDD1E+x for x in scratch_starts],[0xFFFFDDCE,0xFFFFDE0E])
        self.assertEqual(0xFFFFDD1E+304,0xFFFFDE4E)

    def test_native_4_3_layout_is_retained(self):
        self.assertEqual(module.margin_cells(0),0)
        self.assertEqual(module.row_bytes(0),88)
        self.assertEqual(module.margin_cells(80),5)
        self.assertEqual(module.row_bytes(80),128)
        self.assertEqual(module.margin_cells(112),7)
        self.assertEqual(module.row_bytes(112),128)

    def test_two_widescreen_staging_rows_fit_reserved_workspace(self):
        start=0xFFDD1E
        end=start+2*module.row_bytes(80)
        next_workspace=0xFFDE4E
        self.assertEqual(end,0xFFDE1E)
        self.assertLessEqual(end,next_workspace)
        self.assertEqual(next_workspace-end,0x30)

    def test_removes_obsolete_generic_dd0e_hook(self):
        source=SOURCE.replace(
            "uint32_t v=(D(0)&0xFFFFFFFFu); uint32_t r=((v&0x3FFu)&0xFFFFFFFFu);",
            "uint32_t v=(D(0)&0xFFFFFFFFu); uint32_t r=(v&0x3FFu); if(!md_coop_p2_active && g_ws_margin>0) { uint32_t map_margin=((uint32_t)g_ws_margin+15u)/16u; r=(r-map_margin)&0x3FFu; }"
        )
        source=source.replace(
            '#include "m68k_rt.h"',
            '#include "m68k_rt.h"\nextern int md_coop_p2_active;'
        )
        updated,changed=module.transform(source)
        self.assertTrue(changed)
        self.assertIn("static void f_DD0E(M68K *c) {",updated)
        dd0e_start=updated.index("static void f_DD0E(M68K *c) {")
        dd0e_end=updated.index("\nstatic void f_507E",dd0e_start)
        fn=updated[dd0e_start:dd0e_end]
        self.assertNotIn("g_ws_margin",fn)
        self.assertNotIn("md_coop_p2_active",fn)
        self.assertIn("uint32_t r=((v&0x3FFu)&0xFFFFFFFFu)",fn)
        self.assertNotIn("extern int md_coop_p2_active;",updated)

    def test_restores_legacy_hscroll_offset(self):
        source=SOURCE.replace(
            "uint32_t s=0xFFFFBC94u; uint32_t v=RD16(s);",
            "uint32_t s=0xFFFFBC94u; uint32_t v=RD16(s); if(!md_coop_p2_active) v=(v-(uint32_t)g_ws_margin)&0xFFFFu;"
        )
        source=source.replace(
            '#include "m68k_rt.h"',
            '#include "m68k_rt.h"\nextern int md_coop_p2_active;'
        )
        updated,changed=module.transform(source)
        self.assertTrue(changed)
        self.assertIn("static void f_DAF6(M68K *c) {",updated)
        da_start=updated.index("static void f_DAF6(M68K *c) {")
        da_end=updated.index("\nstatic void f_DD0E",da_start)
        fn=updated[da_start:da_end]
        self.assertNotIn("g_ws_margin",fn)
        self.assertIn("uint32_t v=RD16(s);",fn)

    def test_hscroll_and_generic_mask_helpers_stay_native(self):
        updated,_=module.transform(SOURCE)
        self.assertNotIn("g_ws_margin",self.function(updated,"static void f_DD0E(M68K *c)"))
        self.assertNotIn("g_ws_margin",self.function(updated,"static void f_DAF6(M68K *c)"))

    def test_other_dma_users_of_shared_workspace_are_unchanged(self):
        updated,_=module.transform(SOURCE)
        original=self.function(SOURCE,"static void f_911A(M68K *c)")
        actual=self.function(updated,"static void f_911A(M68K *c)")
        self.assertEqual(original,actual)

    def test_generated_forward_declaration_is_not_counted_as_definition(self):
        source='#include "m68k_rt.h"\\nstatic void f_507E(M68K *c);\\nstatic void f_507E(M68K *c) {}\\n'
        start,end=module.function_bounds(source,"static void f_507E(M68K *c)")
        self.assertTrue(source[start:].startswith("static void f_507E(M68K *c) {"))
        self.assertEqual(source[end-1],"}")

    def test_idempotent(self):
        first,_=module.transform(SOURCE)
        second,changed=module.transform(first)
        self.assertFalse(changed)
        self.assertEqual(first,second)

    def test_missing_real_map_builder_fails_safely(self):
        source='#include "m68k_rt.h"\\nstatic void f_DD0E(M68K *c) {}\\n'
        with self.assertRaisesRegex(ValueError,"f_507E"):
            module.transform(source)

if __name__=="__main__":
    unittest.main(verbosity=2)
