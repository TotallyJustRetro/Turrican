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

VDP_H = "typedef struct { int width, height; uint32_t fb[320 * 240]; } VDP;\n"

VDP_C = r"""
#include <stdint.h>
static const int DIM[4] = {32, 64, 32, 128};
static uint32_t color(int c, int m);
static void draw_plane(int y, uint8_t *p, int plane, int w);
static void draw_window(int y, uint8_t *p, int w);
static void draw_sprites(int y, uint8_t *p, int w);
void vdp_render_line(int y){ int W=320; vdp.width=W; vdp.height=240; uint32_t *out=&vdp.fb[y*320]; }
"""

SDL = r"""
#include <stdint.h>
int g_ws_margin = 0;   /* extra pixels each side; 0 = off */
static int cfg;
static uint32_t vdp_fb[480*240], outbuf[480*240];
static void shade(int w,int h){
    int dark=256;
    for(int y=0;y<h;y++) {
        const uint32_t *s=&vdp.fb[y*320];
        uint32_t *d=&outbuf[y*480];
        for(int x=0;x<w;x++) d[x]=s[x];
    }
}
static int reborn_title_logo_visible(void) {
    int y0=0, y1=100;
    int x0=vdp.width/24, x1=vdp.width-vdp.width/24;
    for(int y=y0;y<y1;y+=1) for(int x=x0;x<x1;x+=1) {
        uint32_t p=vdp.fb[y*320+x];
        if(p) return 1;
    }
    return 0;
}
static void make_texture(void) { int base_width=vdp.width; int tw = base_width + g_ws_margin * 2; }
static void frame(void) { int w=vdp.width; int tw=w+g_ws_margin*2; SDL_UpdateTexture(tex,NULL,outbuf,(tw)*4); }
const char *renderer = "direct3d11";
"""

class GenesisWidescreenBaselineTests(unittest.TestCase):
    def make_project(self, root):
        (root / "runtime").mkdir()
        (root / "runtime/harness.c").write_text(HARNESS, encoding="utf-8")
        (root / "runtime/vdp.h").write_text(VDP_H, encoding="utf-8")
        (root / "runtime/vdp.c").write_text(VDP_C, encoding="utf-8")
        (root / "runtime/sdl_main.c").write_text(SDL, encoding="utf-8")
        (root / "config.ini").write_text("aspect=0\n", encoding="utf-8")

    def test_installs_expanded_shared_framebuffer_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self.make_project(root)
            module.patch_harness(root / "runtime/harness.c")
            module.patch_vdp_header(root / "runtime/vdp.h")
            module.patch_vdp(root / "runtime/vdp.c")
            module.patch_sdl(root / "runtime/sdl_main.c")
            module.patch_config(root / "config.ini")
            problems = module.verify(root)
            self.assertEqual(problems, [])
            self.assertIn("fb[480 * 240]", (root / "runtime/vdp.h").read_text())
            self.assertIn("draw_plane(y, pb, 1, WW);", (root / "runtime/vdp.c").read_text())
            self.assertIn("vdp.fb[y*stride]", (root / "runtime/sdl_main.c").read_text())

    def test_camera_and_shared_margin_have_single_owner(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self.make_project(root)
            module.patch_harness(root / "runtime/harness.c")
            module.patch_vdp_header(root / "runtime/vdp.h")
            module.patch_vdp(root / "runtime/vdp.c")
            module.patch_sdl(root / "runtime/sdl_main.c")
            module.patch_config(root / "config.ini")
            self.assertEqual((root / "runtime/harness.c").read_text().count("int g_ws_margin = 0;"), 1)
            sdl = (root / "runtime/sdl_main.c").read_text()
            self.assertNotIn("int g_ws_margin = 0;", sdl)
            self.assertIn("extern int g_ws_margin", sdl)

    def test_keeps_native_window_and_sprites_centered(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self.make_project(root)
            module.patch_harness(root / "runtime/harness.c")
            module.patch_vdp_header(root / "runtime/vdp.h")
            module.patch_vdp(root / "runtime/vdp.c")
            vdp = (root / "runtime/vdp.c").read_text()
            self.assertIn("draw_window(y, pa + margin, W);", vdp)
            self.assertIn("draw_sprites(y, sp + margin, W);", vdp)

    def test_preserves_sdl_renderer_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self.make_project(root)
            module.patch_harness(root / "runtime/harness.c")
            module.patch_vdp_header(root / "runtime/vdp.h")
            module.patch_vdp(root / "runtime/vdp.c")
            module.patch_sdl(root / "runtime/sdl_main.c")
            sdl = (root / "runtime/sdl_main.c").read_text()
            self.assertIn('renderer = "direct3d11"', sdl)

    def test_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self.make_project(root)
            files = [
                ("runtime/harness.c", module.patch_harness),
                ("runtime/vdp.h", module.patch_vdp_header),
                ("runtime/vdp.c", module.patch_vdp),
                ("runtime/sdl_main.c", module.patch_sdl),
                ("config.ini", module.patch_config),
            ]
            for rel, fn in files:
                fn(root / rel)
            snapshots = {rel: (root / rel).read_text() for rel, _ in files}
            for rel, fn in files:
                self.assertFalse(fn(root / rel), rel)
            for rel, _ in files:
                self.assertEqual((root / rel).read_text(), snapshots[rel])

    def test_rejects_unknown_harness_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self.make_project(root)
            path = root / "runtime/harness.c"
            path.write_text("void unrelated(void) {}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "wlogw insertion anchor"):
                module.patch_harness(path)

    def test_title_probe_tolerates_pitch_macros_spacing_and_renamed_function(self):
        for expression in ("vdp.fb[y * 320 + x]", "vdp.fb[y * VDP_FB_WIDTH + x]", "vdp.fb[y * 320u + x]"):
            with self.subTest(expression=expression), tempfile.TemporaryDirectory() as tmp:
                root = pathlib.Path(tmp)
                self.make_project(root)
                path = root / "runtime/sdl_main.c"
                source = path.read_text(encoding="utf-8")
                source = source.replace("reborn_title_logo_visible", "reborn_intro_scan")
                source = source.replace("vdp.fb[y*320+x]", expression)
                path.write_text(source, encoding="utf-8")
                module.patch_sdl(path)
                patched = path.read_text(encoding="utf-8")
                self.assertIn("int stride=vdp.width+g_ws_margin*2;", patched)
                self.assertIn("vdp.fb[y*stride+g_ws_margin+x]", patched)
                self.assertNotIn(expression, patched)

    def test_missing_optional_title_probe_does_not_block_widescreen(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self.make_project(root)
            path = root / "runtime/sdl_main.c"
            source = path.read_text(encoding="utf-8")
            start = source.index("static int reborn_title_logo_visible(void)")
            end = source.index("static void make_texture", start)
            source = source[:start] + source[end:]
            path.write_text(source, encoding="utf-8")
            module.patch_sdl(path)
            patched = path.read_text(encoding="utf-8")
            self.assertIn("const uint32_t *s=&vdp.fb[y*stride];", patched)
            self.assertIn("SDL_UpdateTexture(tex,NULL,outbuf,(tw)*4);", patched)
if __name__ == "__main__":
    unittest.main(verbosity=2)
