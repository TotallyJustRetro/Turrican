import importlib.util
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PATCH = ROOT / "build-overrides" / "patch-genesis-widescreen-baseline.py"
spec = importlib.util.spec_from_file_location("genesis_widescreen_baseline", PATCH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

HARNESS = r"""
#include <stdint.h>
static void wlogw(uint32_t a, uint32_t v, int sz){ if(!wlog) return; uint32_t r[4] = { a, v, sz, rt_trace[(rt_ti - 1) & 63] }; fwrite(r, 16, 1, wlog); }
int md_coop_p2_active = 0;
void bus_wr16(uint32_t a, uint16_t v){ a &= 0xFFFFFF; }
static void dump_shot(void){ char n[64]; sprintf(n, "shot_%04ld.ppm", frame); FILE *f = fopen(n, "wb");
  int W = (vdp.reg[12] & 1) ? 320 : 256, H = (vdp.reg[1] & 8) ? 240 : 224; fprintf(f, "P6\n%d %d\n255\n", W, H);
  for(int y = 0; y < H; y++) for(int x = 0; x < W; x++){ uint32_t p = vdp.fb[y*320+x]; fputc(p>>16,f); fputc(p>>8,f); fputc(p,f); } fclose(f); }
void event(void){
 { static int on = -1; if(on < 0) on = getenv("MD_HASH") != 0; if(on){ uint32_t h = 2166136261u; int W = (vdp.reg[12]&1)?320:256, H = (vdp.reg[1]&8)?240:224;
        for(int y = 0; y < H; y++) for(int x = 0; x < W; x++) h = (h ^ vdp.fb[y*320+x]) * 16777619u; } }
}
"""

VDP_H = """#ifndef VDP_H
#define VDP_H
#include <stdint.h>
typedef struct VDP { int width, height; uint8_t reg[32]; uint16_t vsram[64]; uint32_t fb[320 * 240]; } VDP;
extern VDP vdp;
#endif
"""

VDP_C = r"""
#include <stdint.h>
#include <string.h>
#include "vdp.h"
static const int DIM[4] = {32, 64, 32, 128};
static uint16_t vr16(uint32_t a);
static uint32_t color(int c, int m);
static void draw_plane(int y, uint8_t *dst, int plane, int W){
    int pw=DIM[0],ph=DIM[0],hm=0; uint32_t ht=0,off=0;
    int hs=vr16(ht+off+plane*2)&0x3FF,vmode=(vdp.reg[11]>>2)&1;
    for(int x=0;x<W;x++){
        int vs = vdp.vsram[vmode ? ((x >> 4) * 2 + plane) : plane] & 0x3FF;
        int px = (x - hs) & (pw * 8 - 1), py = (y + vs) & (ph * 8 - 1);
        dst[x]=(uint8_t)(px+py);
    }
}
static void draw_window(int y,uint8_t *dst,int W){ for(int x=0;x<W;x++)dst[x]=0; }
static void draw_sprites(int y,uint8_t *dst,int W){ for(int x=0;x<W;x++)dst[x]=0; }
static void draw_reborn_title_sprite(int y,uint8_t *dst,int W){ (void)y;(void)dst;(void)W; }
static int md_modern_timer_hud_this_frame=1;
void vdp_render_line(int y){
    int W = (vdp.reg[12] & 1) ? 320 : 256;
    vdp.width = W; vdp.height = (vdp.reg[1] & 8) ? 240 : 224;
    uint32_t *out = &vdp.fb[y * 320];
    if(!(vdp.reg[1] & 0x40)){
        for(int x=0;x<W;x++)out[x]=color(0,0);
        return;
    }
    uint8_t pa[320],pb[320],sp[320];
    memset(pa,0,W); memset(pb,0,W); memset(sp,0,W);
    draw_plane(y,pb,1,W); draw_plane(y,pa,0,W);
    draw_window(y,pa,W); draw_sprites(y,sp,W); draw_reborn_title_sprite(y,sp,W);
    if(md_modern_timer_hud_this_frame && y>=vdp.height*3/100 && y<vdp.height*15/100) {
        int x0=W*41/100, x1=W*60/100;
        for(int x=x0;x<x1;x++) { pa[x]=0; sp[x]=0; }
    }
    for(int x=0;x<W;x++){
        uint8_t a = pa[x], b = pb[x], s = sp[x];
        int v=0,mode=0,spr=0;
        if(s&0x40){out[x]=0;continue;}
        out[x]=color(v,mode);
    }
}
"""

SDL = r"""
#include <stdint.h>
static SDL_Window *win;
static SDL_Renderer *ren;
static SDL_Texture *tex;
static int texture_width;
static int cfg;
static uint32_t outbuf[480*240];
int g_ws_margin = 0;   /* extra pixels each side; 0 = off */
static void ws_update(void) {
    if(cfg.aspect==3) { int ww,wh; SDL_GetWindowSize(win,&ww,&wh); g_ws_margin=(ww-320)/2; }
    else g_ws_margin=0;
}
static void make_texture(void) { int base_width=vdp.width; int tw = 320 + g_ws_margin * 2; }
static void shade(int w,int h){
    int dark=256;
    for(int y=0;y<h;y++) {
        const uint32_t *s=&vdp.fb[y*320];
        uint32_t *d=&outbuf[y*480];
        for(int x=0;x<w;x++) d[x]=s[x];
    }
}
static int native_menu_state=0;
static int reborn_game_options_visible(void){ return 0; }
static int native_title_menu_scene_visible(void){ return 0; }
static int native_title_gameplay_hud_visible(void){
    int y=0,x=0; const uint32_t *row=&vdp.fb[y*320]; return row[x]!=0;
}
static int reborn_title_logo_visible(void) {
    int y=0,x=0; uint32_t p=vdp.fb[y*320+x]; return p!=0;
}
static uint32_t native_pause_backdrop[320*240];
static uint32_t native_title_options_backdrop[320*240];
static void native_title_options_save(void) { memcpy(native_title_options_backdrop, vdp.fb, sizeof native_title_options_backdrop); }
static void native_title_options_restore(void) { memcpy(vdp.fb, native_title_options_backdrop, sizeof native_title_options_backdrop); }
static void native_pause_save(void) { memcpy(native_pause_backdrop, vdp.fb, sizeof native_pause_backdrop); }
static void native_pause_restore_alt(void) { memcpy(vdp.fb, native_pause_backdrop, sizeof(native_pause_backdrop)); }
static void native_menu_draw_frame(const uint32_t *backdrop) {
    int w=vdp.width?vdp.width:320,h=vdp.height?vdp.height:224;
    memcpy(vdp.fb,backdrop,sizeof native_pause_backdrop);
    if(native_menu_state!=11) {
        for(int y=0;y<h;y++) {
            uint32_t *row=&vdp.fb[y*320];
            for(int x=0;x<w;x++)row[x]=row[x]>>1;
        }
    }
}
static void compute_dst(int *ww,int *wh) {
    SDL_GetWindowSize(win,ww,wh);
    int w=vdp.width?vdp.width:320,h=vdp.height?vdp.height:224,tw=w+g_ws_margin*2;
    double A=(cfg.aspect==2)?(double)*ww/ *wh:
             (cfg.aspect==1)?(double)w/h:
             (cfg.aspect==3)?(double)tw/h:
             4.0/3.0;
    (void)A;
}
static void frame(void) { int w=vdp.width; int tw=w+g_ws_margin*2; SDL_UpdateTexture(tex,NULL,outbuf,(tw)*4); }
const char *renderer = "direct3d11";
"""

TITLE_EVENT_FIXTURE = r"""
static int native_title_menu_selection=0;
static void title_input_fixture(SDL_Event *e) {
    if(native_menu_state==0 && native_title_menu_scene_visible()) {
        if(e->type==SDL_KEYDOWN && !e->key.repeat) {
            switch(e->key.keysym.sym) {
            case SDLK_RETURN:case SDLK_x:
                if(native_title_menu_selection>=2) {
                    if(native_title_menu_sfx(1)) {
                        native_title_pending_selection=native_title_menu_selection;
                        native_title_pending_open=1;
                    } else {
                        native_title_open_selected();
                    }
                    continue;
                }
                break; /* vanilla START/OPTIONS confirmation remains with the cartridge */
            }
        }
        if(e->type==SDL_CONTROLLERBUTTONDOWN) {
            if(e->cbutton.button==SDL_CONTROLLER_BUTTON_A ||
               e->cbutton.button==SDL_CONTROLLER_BUTTON_START) {
                if(native_title_menu_selection>=2) {
                    if(native_title_menu_sfx(1)) {
                        native_title_pending_selection=native_title_menu_selection;
                        native_title_pending_open=1;
                    } else {
                        native_title_open_selected();
                    }
                    continue;
                }
                break;
            }
            if(e.cbutton.button==SDL_CONTROLLER_BUTTON_B &&
               native_title_menu_selection>=2) {
                native_title_menu_selection=1;
            }
        }
    }
}
static int native_menu_resume_guard=0;
void md_frame_hook(void) {
    if(window_resized) ws_update(); /* resize update happens before the frame boundary */
    native_menu_resume_guard=0;
    ws_update(); /* render-path update after input sampling */
    SDL_RenderPresent(ren);
}
"""

class GenesisWidescreenBaselineTests(unittest.TestCase):
    def make_project(self, root):
        (root / "runtime").mkdir()
        (root / "runtime/harness.c").write_text(HARNESS, encoding="utf-8")
        (root / "runtime/vdp.h").write_text(VDP_H, encoding="utf-8")
        (root / "runtime/vdp.c").write_text(VDP_C, encoding="utf-8")
        (root / "runtime/sdl_main.c").write_text(SDL + TITLE_EVENT_FIXTURE, encoding="utf-8")
        (root / "config.ini").write_text("aspect=0\n", encoding="utf-8")

    def install(self, root):
        module.patch_harness(root / "runtime/harness.c")
        module.patch_vdp_header(root / "runtime/vdp.h")
        module.patch_vdp(root / "runtime/vdp.c")
        module.patch_sdl(root / "runtime/sdl_main.c")
        module.patch_config(root / "config.ini")

    def test_expands_plane_but_preserves_reborn_and_modern_vdp_hooks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp); self.make_project(root); self.install(root)
            vdp=(root/"runtime/vdp.c").read_text()
            self.assertIn("draw_plane(y, pb, 1, WW)",vdp)
            self.assertIn("draw_window(y, pa + margin, W)",vdp)
            self.assertIn("draw_sprites(y, sp + margin, W)",vdp)
            self.assertIn("draw_reborn_title_sprite(y, sp + margin, W)",vdp)
            self.assertIn("pa[x + margin]=0",vdp)
            self.assertIn("sp[x + margin]=0",vdp)
            self.assertIn("if (y == 0) md_ws_begin_frame();",vdp)

    def test_renderer_uses_display_space_offset_and_clamped_vscroll(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp); self.make_project(root); self.install(root)
            vdp=(root/"runtime/vdp.c").read_text()
            self.assertIn("int screen_x = x - g_ws_margin;",vdp)
            self.assertIn("scroll_col = screen_x >> 4",vdp)
            self.assertIn("scroll_col > max_scroll_col",vdp)
            self.assertIn("(screen_x - hs)",vdp)
            self.assertNotIn("(x - hs)",vdp)
            sdl=(root/"runtime/sdl_main.c").read_text()
            self.assertIn("int max_margin = (480 - base_width) / 2;",sdl)
            self.assertIn("ws_target_margin = (game_w - base_width) / 2;",sdl)

    def test_header_exposes_center_and_full_row_helpers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp); self.make_project(root); self.install(root)
            h=(root/"runtime/vdp.h").read_text()
            self.assertIn("uint32_t fb[480 * 240]",h)
            self.assertIn("md_vdp_frame_row(int y)",h)
            self.assertIn("md_vdp_frame_full_row(int y)",h)
            self.assertIn("md_vdp_copy_frame(uint32_t *dst, const uint32_t *src)",h)
            self.assertIn("md_vdp_restore_frame(uint32_t *dst, const uint32_t *src)",h)

    def test_all_menu_and_title_pixels_use_centered_widescreen_stride(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp); self.make_project(root); self.install(root)
            s=(root/"runtime/sdl_main.c").read_text()
            self.assertNotIn("vdp.fb[y*320]",s)
            self.assertNotIn("vdp.fb[py*320]",s)
            self.assertIn("md_vdp_frame_row(y)",s)
            self.assertIn("md_vdp_frame_row(y)",s)
            self.assertIn("native_pause_backdrop[480 * 240]",s)
            self.assertIn("native_title_options_backdrop[480 * 240]",s)
            self.assertIn("md_vdp_frame_full_row(y)",s)
            self.assertIn("md_vdp_copy_frame(native_title_options_backdrop, vdp.fb)",s)
            self.assertIn("md_vdp_restore_frame(vdp.fb, native_title_options_backdrop)",s)
            self.assertIn("md_vdp_restore_frame(vdp.fb, backdrop)",s)
            self.assertIn("md_vdp_restore_frame(vdp.fb, native_pause_backdrop)",s)

    def test_title_menu_exit_arms_widescreen_before_initial_map_preload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp); self.make_project(root); self.install(root)
            s=(root/"runtime/sdl_main.c").read_text()
            self.assertIn("native_title_menu_scene_visible()",s)
            self.assertIn("reborn_game_options_visible()",s)
            self.assertIn("ws_title_menu_seen = 1;",s)
            self.assertIn("native_menu_state == 0 && ws_title_menu_seen",s)
            self.assertIn("native_title_gameplay_hud_visible()",s)
            self.assertIn("native_menu_state > 0",s)
            self.assertLess(s.index("static int native_menu_state;"),
                            s.index("static void ws_update(void)"))
            self.assertIn("ws_title_start_pending = 1;",s)
            self.assertIn("ws_title_start_committed = 1;",s)
            self.assertIn("ws_title_start_waiting_for_hud = 1;",s)
            self.assertEqual(s.count("if(native_title_menu_selection==0) ws_title_start_pending = 1;"),2)
            self.assertIn("ws_target_margin = 0;",s)
            self.assertIn("void md_ws_begin_frame(void)",s)
            frame=s[s.index("void md_frame_hook(void)"):]
            input_at=frame.index("native_menu_resume_guard=0;")
            update_marker="ws_update();"
            first_update=frame.index(update_marker)
            second_update=frame.index(update_marker,first_update+len(update_marker))
            update_positions=[first_update,second_update]
            self.assertEqual(frame.count(update_marker),2)
            self.assertEqual(len(update_positions),2)  # resize path + render path
            self.assertLess(update_positions[0],input_at)
            post_input=[pos for pos in update_positions if pos>input_at]
            self.assertEqual(len(post_input),1)
            self.assertLess(input_at,post_input[0])
            self.assertLess(post_input[0],frame.index("SDL_RenderPresent(ren);"))
            self.assertLess(frame.index("SDL_RenderPresent(ren);"),frame.index("md_ws_begin_frame();"))
            self.assertIn("(cfg.aspect==3 && ws_gameplay_latched)?(double)tw/h",s)
            self.assertIn("4.0/3.0;",s)

    def test_preserves_sdl_renderer_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp); self.make_project(root); self.install(root)
            s=(root/"runtime/sdl_main.c").read_text()
            self.assertIn('renderer = "direct3d11"',s)

    def test_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp); self.make_project(root); self.install(root)
            files = [
                ("runtime/harness.c", module.patch_harness),
                ("runtime/vdp.h", module.patch_vdp_header),
                ("runtime/vdp.c", module.patch_vdp),
                ("runtime/sdl_main.c", module.patch_sdl),
                ("config.ini", module.patch_config),
            ]
            snapshots={rel:(root/rel).read_text() for rel,_ in files}
            for rel,fn in files: self.assertFalse(fn(root/rel),rel)
            for rel,_ in files: self.assertEqual((root/rel).read_text(),snapshots[rel])

if __name__ == "__main__":
    unittest.main(verbosity=2)
