#!/usr/bin/env python3
"""Port corrected expanded-camera widescreen behavior to Genesis VDP/GPU path.

Run after patch-local-coop-runtime.py and before the P1-only camera hook and
GPU installers. SDL's Direct3D 11 renderer selection is deliberately untouched.
"""
from __future__ import annotations
import argparse
import re
import sys
from pathlib import Path

MARGIN_DECL = "int g_ws_margin = 0;"

VDP_RENDER_LINE = r'''void vdp_render_line(int y){
    int W = (vdp.reg[12] & 1) ? 320 : 256;
    vdp.width = W; vdp.height = (vdp.reg[1] & 8) ? 240 : 224;
    /* CPU bus hook already subtracts the camera margin from $FFBC94/$FFBC96. */
    int margin = g_ws_margin;
    if(margin < 0) margin = 0;
    if(margin > (480 - W) / 2) margin = (480 - W) / 2;
    int WW = W + margin * 2;
    uint32_t *out = &vdp.fb[y * WW];
    int bdi = ((vdp.reg[7] >> 4) & 3) * 16 + (vdp.reg[7] & 15);
    int sh  = vdp.reg[12] & 8;
    if(!(vdp.reg[1] & 0x40)){
        for(int x = 0; x < WW; x++) out[x] = color(vdp.cram[bdi], 0);
        return;
    }
    uint8_t pa[480], pb[480], sp[480];
    memset(pa, 0, WW); memset(pb, 0, WW); memset(sp, 0, WW);
    draw_plane(y, pb, 1, WW);
    draw_plane(y, pa, 0, WW);
    /* Window and sprites remain native width, centred in the expanded output. */
    draw_window(y, pa + margin, W);
    draw_sprites(y, sp + margin, W);
    for(int x = 0; x < WW; x++){
        uint8_t a = pa[x], b = pb[x], s = sp[x];
        int v = bdi, mode = 0, spr = 0;
        int hip = ((a & 15) && (a & 0x80)) || ((b & 15) && (b & 0x80));
        if((s & 15) && (s & 0x80))       { v = s; spr = 1; }
        else if((a & 15) && (a & 0x80))  v = a;
        else if((b & 15) && (b & 0x80))  v = b;
        else if(s & 15)                 { v = s; spr = 1; }
        else if(a & 15)                 v = a;
        else if(b & 15)                 v = b;
        if(sh){
            if(spr && (s & 0x30) == 0x30 && ((s & 15) == 14 || (s & 15) == 15)){
                int u = (a & 15) ? a : (b & 15) ? b : bdi;
                if((a & 15) && (a & 0x80)) u = a;
                else if((b & 15) && (b & 0x80)) u = b;
                v = u & 0x3F; mode = ((s & 15) == 15) ? 1 : (hip ? 2 : 0);
            } else if(!spr && !hip) mode = 1;
        }
        out[x] = color(vdp.cram[v & 0x3F], mode);
    }
}'''

SHADE = r'''static void shade(int w,int h) {
    int dark = 256-256*cfg.scan_pct/100;
    int stride = w + g_ws_margin * 2;
    for(int y=0;y<h;y++) {
        /* The software VDP and GPU renderer write rows at the expanded stride. */
        const uint32_t *s=&vdp.fb[y*stride];
        uint32_t *d=&outbuf[y*stride];
        for(int x=0;x<stride;x++) {
            uint32_t p=s[x];
            if(cfg.shader&2) {
                uint32_t a=s[x>0?x-1:x], b2=s[x<stride-1?x+1:x];
                uint32_t r=(((a>>16)&255)+2*((p>>16)&255)+((b2>>16)&255))>>2;
                uint32_t g=(((a>>8)&255)+2*((p>>8)&255)+((b2>>8)&255))>>2;
                uint32_t bl=((a&255)+2*(p&255)+((b2)&255))>>2;
                p=(r<<16)|(g<<8)|bl;
            }
            d[x]=(cfg.shader&1)&&(y&1)?mulc(p,dark):(0xFF000000u|p);
        }
    }
}'''

def function_bounds(text: str, signature: str) -> tuple[int, int]:
    if text.count(signature) != 1:
        raise ValueError(f"expected one {signature!r}, found {text.count(signature)}")
    start = text.index(signature)
    brace = text.find("{", start)
    if brace < 0: raise ValueError(f"opening brace missing for {signature}")
    depth = 0
    for i in range(brace, len(text)):
        if text[i] == "{": depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0: return start, i + 1
    raise ValueError(f"unterminated function {signature}")

def replace_function(text: str, signature: str, replacement: str) -> tuple[str, bool]:
    start, end = function_bounds(text, signature)
    if text[start:end] == replacement: return text, False
    return text[:start] + replacement + text[end:], True

def function_containing(text: str, token: str) -> tuple[int, int]:
    """Find the C function definition containing token, without relying on its name."""
    token_at = text.find(token)
    if token_at < 0:
        raise ValueError(f"function token not found: {token}")
    signature = re.compile(
        r"(?m)^[ \t]*(?:static[ \t]+)?[A-Za-z_][A-Za-z0-9_ \t*]*?"
        r"[A-Za-z_][A-Za-z0-9_]*[ \t]*\([^;{}]*\)[ \t]*\{"
    )
    candidates = [m for m in signature.finditer(text, 0, token_at)]
    for match in reversed(candidates):
        start = match.start()
        brace = match.end() - 1
        depth = 0
        for i in range(brace, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    if token_at < end:
                        return start, end
                    break
    raise ValueError(f"could not locate C function containing {token}")

def patch_harness(path: Path) -> bool:
    s = path.read_text(encoding="utf-8")
    if s.count(MARGIN_DECL) > 1: raise ValueError("duplicate g_ws_margin definitions in harness.c")
    changed = False
    if MARGIN_DECL not in s:
        anchor = "static void wlogw(uint32_t a, uint32_t v, int sz){ if(!wlog) return; uint32_t r[4] = { a, v, sz, rt_trace[(rt_ti - 1) & 63] }; fwrite(r, 16, 1, wlog); }"
        if s.count(anchor) != 1: raise ValueError("harness.c wlogw insertion anchor not found uniquely")
        s = s.replace(anchor, anchor + "\n/* Active extra pixels per side, owned by SDL window geometry. */\n" + MARGIN_DECL, 1)
        changed = True
    dump = r'''static void dump_shot(void){
  char n[64]; sprintf(n, "shot_%04ld.ppm", frame); FILE *f = fopen(n, "wb");
  int W = (vdp.reg[12] & 1) ? 320 : 256, H = (vdp.reg[1] & 8) ? 240 : 224;
  int margin = g_ws_margin; if(margin < 0) margin = 0; if(margin > (480-W)/2) margin = (480-W)/2;
  int WW = W + margin * 2;
  fprintf(f, "P6\n%d %d\n255\n", WW, H);
  for(int y = 0; y < H; y++) for(int x = 0; x < WW; x++){
    uint32_t p = vdp.fb[y*WW+x]; fputc(p>>16,f); fputc(p>>8,f); fputc(p,f);
  }
  fclose(f);
}'''
    s, did = replace_function(s, "static void dump_shot(void)", dump); changed |= did
    old = "int W = (vdp.reg[12]&1)?320:256, H = (vdp.reg[1]&8)?240:224;\n        for(int y = 0; y < H; y++) for(int x = 0; x < W; x++) h = (h ^ vdp.fb[y*320+x]) * 16777619u;"
    new = "int W = (vdp.reg[12]&1)?320:256, H = (vdp.reg[1]&8)?240:224; int margin = g_ws_margin; if(margin < 0) margin = 0; if(margin > (480-W)/2) margin = (480-W)/2; int WW = W + margin*2;\n        for(int y = 0; y < H; y++) for(int x = 0; x < W; x++) h = (h ^ vdp.fb[y*WW+margin+x]) * 16777619u;"
    if old in s: s = s.replace(old, new, 1); changed = True
    elif new not in s: raise ValueError("MD_HASH fixed-pitch framebuffer sample not found")
    path.write_text(s, encoding="utf-8", newline="\n")
    return changed

ROW_HELPERS = r'''
extern int g_ws_margin;
static inline int md_vdp_frame_margin(void) {
    int w = vdp.width ? vdp.width : 320;
    int m = g_ws_margin;
    if (m < 0) m = 0;
    if (m > (480 - w) / 2) m = (480 - w) / 2;
    return m;
}
static inline int md_vdp_frame_stride(void) {
    int w = vdp.width ? vdp.width : 320;
    return w + md_vdp_frame_margin() * 2;
}
/* Native 4:3 region, used by HUD, title art, pause UI and menus. */
static inline uint32_t *md_vdp_frame_row(int y) {
    return &vdp.fb[y * md_vdp_frame_stride() + md_vdp_frame_margin()];
}
/* Whole widened row, used by the video presenter and full-screen effects. */
static inline uint32_t *md_vdp_frame_full_row(int y) {
    return &vdp.fb[y * md_vdp_frame_stride()];
}
/* Backdrops use a fixed 480-pixel pitch so they can be restored at H32/H40
   and with/without margins without treating a 320-pitch frame as 480-pitch. */
static inline void md_vdp_copy_frame(uint32_t *dst, const uint32_t *src) {
    int stride = md_vdp_frame_stride();
    for (int y = 0; y < 240; y++) {
        for (int x = 0; x < stride; x++) dst[y * 480 + x] = src[y * stride + x];
        for (int x = stride; x < 480; x++) dst[y * 480 + x] = 0;
    }
}
static inline void md_vdp_restore_frame(uint32_t *dst, const uint32_t *src) {
    int stride = md_vdp_frame_stride();
    for (int y = 0; y < 240; y++)
        for (int x = 0; x < stride; x++) dst[y * stride + x] = src[y * 480 + x];
}
void md_ws_begin_frame(void);
'''

def patch_vdp_header(path: Path) -> bool:
    s = path.read_text(encoding="utf-8")
    changed = False
    if not re.search(r"uint32_t\s+fb\s*\[\s*480\s*\*\s*240\s*\]\s*;", s):
        fb = re.search(r"uint32_t\s+fb\s*\[[^\]]+\]\s*;", s)
        if not fb:
            raise ValueError("vdp.h framebuffer declaration not found")
        s = s[:fb.start()] + "uint32_t fb[480 * 240]; /* expanded H40 viewport */" + s[fb.end():]
        changed = True
    if "md_vdp_frame_stride(void)" not in s:
        anchor = "extern VDP vdp;"
        if s.count(anchor) != 1:
            raise ValueError("vdp.h extern VDP declaration not found uniquely")
        s = s.replace(anchor, anchor + "\n" + ROW_HELPERS, 1)
        changed = True
    elif "md_vdp_frame_row(int y)" not in s or "md_vdp_frame_full_row(int y)" not in s:
        raise ValueError("vdp.h contains an incomplete widescreen framebuffer helper set")
    path.write_text(s, encoding="utf-8", newline="\n")
    return changed

def patch_draw_plane(s: str) -> tuple[str, bool]:
    start, end = function_bounds(s, "static void draw_plane(int y, uint8_t *dst, int plane, int W)")
    fn = s[start:end]
    if "int screen_x = x - g_ws_margin;" in fn:
        return s, False
    old_vs = re.compile(
        r"int\s+vs\s*=\s*vdp\.vsram\s*\[\s*vmode\s*\?\s*\(\(\s*x\s*>>\s*4\s*\)\s*\*\s*2\s*\+\s*plane\s*\)\s*:\s*plane\s*\]\s*&\s*0x3FF\s*;"
    )
    match = old_vs.search(fn)
    if not match:
        raise ValueError("draw_plane VSRAM 16-pixel column lookup was not found")
    new_vs = (
        "int screen_x = x - g_ws_margin;\n"
        "        /* VSRAM column scroll is only defined for the native H32/H40 viewport. "
        "Use the nearest edge column for the extra left/right area. */\n"
        "        int scroll_col = screen_x >> 4;\n"
        "        int max_scroll_col = ((vdp.reg[12] & 1) ? 20 : 16) - 1;\n"
        "        if (scroll_col < 0) scroll_col = 0;\n"
        "        if (scroll_col > max_scroll_col) scroll_col = max_scroll_col;\n"
        "        int vs = vdp.vsram[vmode ? (scroll_col * 2 + plane) : plane] & 0x3FF;"
    )
    fn = fn[:match.start()] + new_vs + fn[match.end():]
    px_old = re.compile(r"int\s+px\s*=\s*\(\s*x\s*-\s*hs\s*\)\s*&")
    fn, n = px_old.subn("int px = (screen_x - hs) &", fn, count=1)
    if n != 1:
        raise ValueError("draw_plane pixel sampling expression was not found")
    return s[:start] + fn + s[end:], True

def patch_vdp(path: Path) -> bool:
    s = path.read_text(encoding="utf-8")
    changed = False
    decl = "extern int g_ws_margin; /* defined in harness.c */"
    anchor = "static const int DIM[4] = {32, 64, 32, 128};"
    if decl not in s:
        if s.count(anchor) != 1:
            raise ValueError("vdp.c DIM insertion anchor not found uniquely")
        s = s.replace(anchor, anchor + "\n\n" + decl, 1)
        changed = True
    elif s.count(decl) != 1:
        raise ValueError("duplicate g_ws_margin declarations in vdp.c")

    s, did = patch_draw_plane(s)
    changed |= did

    start, end = function_bounds(s, "void vdp_render_line(int y)")
    fn = s[start:end]

    # Apply any pending aspect/title/gameplay transition before drawing line 0.
    if "md_ws_begin_frame();" not in fn:
        height_line = re.search(r"vdp\.width\s*=\s*W\s*;\s*vdp\.height\s*=\s*[^;]+;", fn)
        if not height_line:
            raise ValueError("vdp_render_line width/height initialization not found")
        call = "\n#ifdef MD_SDL\n    if (y == 0) md_ws_begin_frame();\n#endif"
        fn = fn[:height_line.end()] + call + fn[height_line.end():]
        changed = True

    if "int WW = W + margin * 2;" not in fn:
        height_line = re.search(r"vdp\.width\s*=\s*W\s*;\s*vdp\.height\s*=\s*[^;]+;", fn)
        if not height_line:
            raise ValueError("vdp_render_line width/height initialization not found")
        wide = (
            "\n    int margin = g_ws_margin;\n"
            "    if (margin < 0) margin = 0;\n"
            "    if (margin > (480 - W) / 2) margin = (480 - W) / 2;\n"
            "    int WW = W + margin * 2;"
        )
        fn = fn[:height_line.end()] + wide + fn[height_line.end():]
        changed = True

    # Widen the row pitch and scratch planes, while preserving any VDP hooks
    # already installed by Reborn and Modern Mode.
    fn, n = re.subn(
        r"(&\s*vdp\.fb\s*\[\s*y\s*\*\s*)(?:320|W)(\s*\])",
        r"&vdp.fb[y * WW]",
        fn,
        count=1
    )
    if n:
        changed = True
    elif not re.search(r"&\s*vdp\.fb\s*\[\s*y\s*\*\s*WW\s*\]", fn):
        raise ValueError("vdp_render_line output row pointer is not widened")

    fn, n = re.subn(
        r"uint8_t\s+pa\s*\[\s*320\s*\]\s*,\s*pb\s*\[\s*320\s*\]\s*,\s*sp\s*\[\s*320\s*\]\s*;",
        "uint8_t pa[480], pb[480], sp[480];",
        fn,
        count=1
    )
    if n:
        changed = True
    elif not re.search(r"uint8_t\s+pa\s*\[\s*480\s*\]", fn):
        raise ValueError("vdp_render_line 480-pixel scratch arrays are missing")

    for name in ("pa", "pb", "sp"):
        fn, n = re.subn(
            rf"memset\(\s*{name}\s*,\s*0\s*,\s*(?:320|W)\s*\)",
            f"memset({name}, 0, WW)",
            fn
        )
        changed |= bool(n)

    for plane, dst in ((1, "pb"), (0, "pa")):
        pattern = re.compile(rf"draw_plane\(\s*y\s*,\s*{dst}\s*,\s*{plane}\s*,\s*W\s*\)")
        fn, n = pattern.subn(f"draw_plane(y, {dst}, {plane}, WW)", fn, count=1)
        if not n and f"draw_plane(y, {dst}, {plane}, WW)" not in fn:
            raise ValueError(f"draw_plane {dst} call not found")
        changed |= bool(n)

    fn, n = re.subn(
        r"draw_window\(\s*y\s*,\s*pa\s*,\s*W\s*\)",
        "draw_window(y, pa + margin, W)",
        fn,
        count=1
    )
    changed |= bool(n)
    if not n and "draw_window(y, pa + margin, W)" not in fn:
        raise ValueError("draw_window call not found")

    fn, n = re.subn(
        r"draw_sprites\(\s*y\s*,\s*sp\s*,\s*W\s*\)",
        "draw_sprites(y, sp + margin, W)",
        fn,
        count=1
    )
    changed |= bool(n)
    if not n and "draw_sprites(y, sp + margin, W)" not in fn:
        raise ValueError("draw_sprites call not found")

    for reborn_old in ("draw_reborn_title_sprite(y, sp, W)", "draw_reborn_title_sprite(y,sp,W)"):
        if reborn_old in fn:
            fn = fn.replace(reborn_old, "draw_reborn_title_sprite(y, sp + margin, W)", 1)
            changed = True
            break

    # The custom Modern Mode timer mask addresses native-screen coordinates.
    if "md_modern_timer_hud_this_frame" in fn:
        mask_start = fn.find("if(md_modern_timer_hud_this_frame")
        mask_end = fn.find("\n    }", mask_start)
        if mask_start >= 0 and mask_end > mask_start:
            mask = fn[mask_start:mask_end]
            mask2 = mask.replace("pa[x]", "pa[x + margin]").replace("sp[x]", "sp[x + margin]")
            if mask2 != mask:
                fn = fn[:mask_start] + mask2 + fn[mask_end:]
                changed = True

    # Widen the final plane/sprite priority composition loop, not the smaller
    # native-width loops used by window, sprite and HUD helpers.
    pixel_marker = "uint8_t a = pa[x]"
    if pixel_marker not in fn:
        pixel_marker = "uint8_t a=pa[x]"
    pixel_at = fn.find(pixel_marker)
    if pixel_at < 0:
        raise ValueError("VDP priority composition loop marker not found")
    loop_start = fn.rfind("for", 0, pixel_at)
    loop_header = fn[loop_start:pixel_at]
    loop_header2, n = re.subn(r"x\s*<\s*W\s*;", "x < WW;", loop_header, count=1)
    if n:
        fn = fn[:loop_start] + loop_header2 + fn[pixel_at:]
        changed = True
    elif not re.search(r"x\s*<\s*WW", loop_header):
        raise ValueError("VDP priority composition loop is not widened")

    # The display-disabled backdrop must fill the extra columns too.
    fn, n = re.subn(
        r"for\s*\(\s*int\s+x\s*=\s*0\s*;\s*x\s*<\s*W\s*;\s*x\+\+\s*\)\s*out\[x\]",
        "for(int x = 0; x < WW; x++) out[x]",
        fn,
        count=1
    )
    changed |= bool(n)

    if fn != s[start:end]:
        s = s[:start] + fn + s[end:]
        changed = True
    path.write_text(s, encoding="utf-8", newline="\n")
    return changed

def patch_title_start_activation(source: str) -> tuple[str, bool]:
    """Arm widescreen from the actual title START input before ROM processing."""
    changed = False
    marker = "if(native_title_menu_selection==0) ws_title_start_pending = 1;"
    if source.count(marker) == 2:
        return source, False
    keyboard_marker = "break; /* vanilla START/OPTIONS confirmation remains with the cartridge */"
    if source.count(keyboard_marker) == 1:
        at = source.index(keyboard_marker)
        line_start = source.rfind("\n", 0, at) + 1
        indent = source[line_start:at]
        source = source[:at] + (
            "if(native_title_menu_selection==0) ws_title_start_pending = 1;\n"
            + indent + keyboard_marker
        ) + source[at + len(keyboard_marker):]
        changed = True
    elif source.count("if(native_title_menu_selection==0) ws_title_start_pending = 1;") < 1:
        raise ValueError("title keyboard START confirmation hook not found")

    controller_break = re.compile(
        r"(?m)^(?P<break_indent>[ \t]*)break;\n"
        r"(?P<close_indent>[ \t]*)\}\n"
        r"(?P<if_indent>[ \t]*)if\(e\.cbutton\.button==SDL_CONTROLLER_BUTTON_B\s*&&"
    )
    matches = list(controller_break.finditer(source))
    if len(matches) == 1:
        match = matches[0]
        replacement = (
            match.group("break_indent")
            + "if(native_title_menu_selection==0) ws_title_start_pending = 1;\n"
            + match.group("break_indent") + "break;\n"
            + match.group("close_indent") + "}\n"
            + match.group("if_indent") + "if(e.cbutton.button==SDL_CONTROLLER_BUTTON_B &&"
        )
        source = source[:match.start()] + replacement + source[match.end():]
        changed = True
    elif len(matches) != 0:
        raise ValueError("title controller START confirmation anchor is ambiguous")
    elif source.count("if(native_title_menu_selection==0) ws_title_start_pending = 1;") < 2:
        raise ValueError("title controller START confirmation hook not found")

    if source.count("if(native_title_menu_selection==0) ws_title_start_pending = 1;") != 2:
        raise ValueError("expected keyboard and controller START arming hooks exactly once")
    return source, changed

def patch_frame_boundary_commit(source: str) -> tuple[str, bool]:
    """Update the target after input polling; commit margin after the old frame."""
    start, end = function_bounds(source, "void md_frame_hook(void)")
    fn = source[start:end]
    changed = False
    present_marker = "SDL_RenderPresent(ren);"
    if fn.count(present_marker) < 1:
        raise ValueError("md_frame_hook presentation point not found")

    # The native SDL hook has an earlier ws_update() inside its window-resize
    # event branch. That is not the frame-boundary update: it runs before the
    # remaining input is processed. Reuse only the call after the input reset,
    # which is the render-path update immediately before the current frame is
    # presented. If absent, install one at that boundary.
    input_anchor = "native_menu_resume_guard=0;"
    if fn.count(input_anchor) != 1:
        raise ValueError("md_frame_hook input-sampling boundary not found uniquely")
    input_at = fn.index(input_anchor) + len(input_anchor)
    present_at = fn.rfind(present_marker)
    update_marker = "ws_update();"
    post_input_updates = [
        match.start()
        for match in re.finditer(re.escape(update_marker), fn)
        if match.start() >= input_at and match.start() < present_at
    ]
    if len(post_input_updates) > 1:
        raise ValueError("md_frame_hook contains duplicate post-input widescreen target updates")
    if not post_input_updates:
        fn = fn[:input_at] + "\n    ws_update();" + fn[input_at:]
        changed = True

    # Recompute positions after a possible insertion.
    present_at = fn.rfind(present_marker)
    if fn.count("md_ws_begin_frame();") > 1:
        raise ValueError("md_frame_hook contains duplicate widescreen frame-boundary commits")
    if "md_ws_begin_frame();" in fn:
        commit_at = fn.find("md_ws_begin_frame();", present_at)
        if commit_at < 0:
            raise ValueError("md_ws_begin_frame() must run after presenting the current frame")
    else:
        at = present_at + len(present_marker)
        fn = fn[:at] + (
            "\n    /* Apply a menu-confirmed aspect change only after the old frame is\n"
            "       presented, but before the next emulated frame can run f_507E. */\n"
            "    md_ws_begin_frame();"
        ) + fn[at:]
        changed = True

    return (source[:start] + fn + source[end:], True) if changed else (source, False)


def patch_sdl(path: Path) -> bool:
    s = path.read_text(encoding="utf-8")
    changed = False
    own = "int g_ws_margin = 0;   /* extra pixels each side; 0 = off */"
    ext = "extern int g_ws_margin;   /* defined in harness.c; set here when widescreen is active */"
    if own in s:
        s = s.replace(own, ext, 1)
        changed = True
    elif ext not in s:
        raise ValueError("SDL widescreen margin definition not found")
    elif s.count(ext) != 1:
        raise ValueError("duplicate SDL g_ws_margin declarations")

    # HUD detection is supplied by the custom title/menu patch. Widescreen is
    # latched only after gameplay begins, so intro logos and the title screen
    # remain native 4:3 compositions.
    prototypes = (
        /* The native menu storage is declared later in this translation unit. */
        "static int native_menu_state;\n"
        "static int native_title_menu_scene_visible(void);\n"
        "static int native_title_gameplay_hud_visible(void);\n"
        "static int reborn_game_options_visible(void);\n"
        "static int ws_title_menu_seen = 0;\n"
        "static int ws_title_start_pending = 0;\n"
        "static int ws_title_start_committed = 0;\n"
        "static int ws_title_start_waiting_for_hud = 0;\n"
        "static int ws_gameplay_latched = 0;\n"
        "static int ws_missing_hud_frames = 0;\n"
        "static int ws_target_margin = 0;\n"
    )
    if "static int ws_gameplay_latched = 0;" not in s:
        anchor = ext + "\n"
        if s.count(anchor) != 1:
            raise ValueError("SDL margin extern insertion anchor not found uniquely")
        s = s.replace(anchor, anchor + prototypes, 1)
        changed = True

    ws_update = r'''static void ws_update(void) {
    if (ws_title_start_pending) {
        /* SDL has consumed START from the title menu. Arm the next VDP frame
           now, before the cartridge consumes the same input and calls f_507E. */
        ws_title_start_pending = 0;
        ws_title_start_committed = 1;
        ws_title_start_waiting_for_hud = 1;
        ws_gameplay_latched = 1;
        ws_missing_hud_frames = 0;
    } else if (reborn_game_options_visible()) {
        /* OPTIONS remains native 4:3; it is distinct from choosing START. */
        ws_title_start_committed = 0;
        ws_title_start_waiting_for_hud = 0;
        ws_gameplay_latched = 0;
        ws_missing_hud_frames = 0;
    } else if (ws_title_start_committed && ws_title_start_waiting_for_hud) {
        /* Keep widescreen armed through the title-to-level transition. A red
           gameplay HUD confirms entry; only then may a later title return
           disable the latch. */
        if (native_title_gameplay_hud_visible())
            ws_title_start_waiting_for_hud = 0;
        ws_gameplay_latched = 1;
        ws_missing_hud_frames = 0;
    } else if (native_title_menu_scene_visible()) {
        /* A later return to the main title restores the centered 4:3 layout. */
        ws_title_menu_seen = 1;
        ws_title_start_committed = 0;
        ws_gameplay_latched = 0;
        ws_missing_hud_frames = 0;
    } else if (ws_title_start_committed) {
        ws_gameplay_latched = 1;
        ws_missing_hud_frames = 0;
    } else if (native_menu_state == 0 && ws_title_menu_seen) {
        /* Fallback if the ROM leaves the title without a recognized SDL START. */
        ws_gameplay_latched = 1;
        ws_missing_hud_frames = 0;
    } else if (native_title_gameplay_hud_visible()) {
        /* Fallback for direct gameplay entry without seeing the title menu. */
        ws_gameplay_latched = 1;
        ws_missing_hud_frames = 0;
    } else if (native_menu_state > 0) {
        /* Keep the current aspect while a native pause/options modal is open. */
        ws_missing_hud_frames = 0;
    } else if (ws_gameplay_latched && ++ws_missing_hud_frames > 120) {
        ws_gameplay_latched = 0;
    }

    if (cfg.aspect == 3 && ws_gameplay_latched) {
        int ww,wh; SDL_GetWindowSize(win,&ww,&wh);
        int base_width = vdp.width ? vdp.width : 320;
        int max_margin = (480 - base_width) / 2;
        double scale = (double)wh / 224.0;
        int game_w = (int)(ww / scale);
        ws_target_margin = (game_w - base_width) / 2;
        if(ws_target_margin < 0) ws_target_margin = 0;
        if(ws_target_margin > max_margin) ws_target_margin = max_margin;
    } else {
        ws_target_margin = 0;
    }
}'''
    s, did = replace_function(s, "static void ws_update(void)", ws_update)
    changed |= did

    s, did = patch_title_start_activation(s)
    changed |= did

    s, did = patch_frame_boundary_commit(s)
    changed |= did

    if "void md_ws_begin_frame(void)" not in s:
        begin_frame = r'''void md_ws_begin_frame(void) {
    int target = ws_target_margin;
    int base_width = vdp.width ? vdp.width : 320;
    int max_margin = (480 - base_width) / 2;
    if (target < 0) target = 0;
    if (target > max_margin) target = max_margin;
    if (g_ws_margin != target) {
        g_ws_margin = target;
        if (ren) make_texture();
    }
}'''
        _, make_end = function_bounds(s, "static void make_texture(void)")
        s = s[:make_end] + "\n\n" + begin_frame + s[make_end:]
        changed = True
    # The texture allocation follows the live H32/H40 mode.
    s, n = re.subn(
        r"int\s+base_width\s*=\s*vdp\.width\s*;",
        "int base_width = vdp.width ? vdp.width : 320;",
        s,
        count=1
    )
    changed |= bool(n)
    if "int base_width = vdp.width ? vdp.width : 320;" not in s:
        s, n = re.subn(
            r"(static void make_texture\(void\)\s*\{)",
            r"\1\n    int base_width = vdp.width ? vdp.width : 320;",
            s,
            count=1
        )
        changed |= bool(n)
    s, n = re.subn(
        r"int\s+tw\s*=\s*320\s*\+\s*g_ws_margin\s*\*\s*2\s*;",
        "int tw = base_width + g_ws_margin * 2;",
        s,
        count=1
    )
    changed |= bool(n)
    if "int tw = base_width + g_ws_margin * 2;" not in s:
        raise ValueError("SDL texture allocation no longer uses the active VDP width")

    # The custom menu renderer compares texture_width before presenting. Keep
    # that marker synchronized whenever md_ws_begin_frame recreates the texture.
    if "texture_width" in s:
        make_start, make_end = function_bounds(s, "static void make_texture(void)")
        make_fn = s[make_start:make_end]
        if not re.search(r"texture_width\s*=\s*tw\s*;", make_fn):
            make_fn = make_fn[:-1] + "\n    texture_width = tw;\n}"
            s = s[:make_start] + make_fn + s[make_end:]
            changed = True

    # Convert title/HUD/game-options/pause drawing to the centered native
    # viewport. Their X coordinates remain native; only the framebuffer pitch
    # and starting column change.
    row_re = re.compile(r"&\s*vdp\.fb\s*\[\s*([A-Za-z_][A-Za-z0-9_]*)\s*\*\s*320\s*\]")
    s, n = row_re.subn(lambda m: f"md_vdp_frame_row({m.group(1)})", s)
    changed |= bool(n)
    pixel_re = re.compile(
        r"vdp\.fb\s*\[\s*([A-Za-z_][A-Za-z0-9_]*)\s*\*\s*320\s*\+\s*([A-Za-z_][A-Za-z0-9_]*)\s*\]"
    )
    s, n = pixel_re.subn(lambda m: f"md_vdp_frame_row({m.group(1)})[{m.group(2)}]", s)
    changed |= bool(n)

    # Store and restore backdrops row-by-row at a stable 480-pixel pitch.
    # This works for H32/H40 and both 4:3 and expanded frames.
    s, n = re.subn(
        r"memcpy\(\s*(native_pause_backdrop|native_title_options_backdrop)\s*,\s*vdp\.fb\s*,\s*sizeof\s*\(?\s*\1\s*\)?\s*\)",
        r"md_vdp_copy_frame(\1, vdp.fb)",
        s
    )
    changed |= bool(n)
    s, n = re.subn(
        r"memcpy\(\s*vdp\.fb\s*,\s*(native_pause_backdrop|native_title_options_backdrop)\s*,\s*sizeof\s*\(?\s*\1\s*\)?\s*\)",
        r"md_vdp_restore_frame(vdp.fb, \1)",
        s
    )
    changed |= bool(n)
    s, n = re.subn(
        r"memcpy\(\s*vdp\.fb\s*,\s*backdrop\s*,\s*sizeof\s*\(?\s*native_pause_backdrop\s*\)?\s*\)",
        "md_vdp_restore_frame(vdp.fb, backdrop)",
        s
    )
    changed |= bool(n)

    # Backdrop snapshots must hold the whole 480x240 framebuffer, not the first
    # 320x240 contiguous words of a widened, row-strided image.
    for name in ("native_pause_backdrop", "native_title_options_backdrop"):
        s, n = re.subn(
            rf"{name}\s*\[\s*320\s*\*\s*240\s*\]",
            f"{name}[480 * 240]",
            s,
            count=1
        )
        changed |= bool(n)

    # Pause dimming spans the full expanded frame; menu panels themselves use
    # md_vdp_frame_row() and stay centered in the original playfield.
    if "static void native_menu_draw_frame(const uint32_t *backdrop)" in s:
        st, en = function_bounds(s, "static void native_menu_draw_frame(const uint32_t *backdrop)")
        fn = s[st:en]
        fn2 = fn.replace(
            "uint32_t *row=md_vdp_frame_row(y);",
            "uint32_t *row=md_vdp_frame_full_row(y);",
            1
        )
        fn2 = fn2.replace(
            "for(int x=0;x<w;x++)",
            "for(int x=0;x<md_vdp_frame_stride();x++)",
            1
        )
        if fn2 != fn:
            s = s[:st] + fn2 + s[en:]
            changed = True

    aspect_re = re.compile(r"\(cfg\.aspect\s*==\s*3\)\s*\?\s*\(double\)\s*tw\s*/\s*h")
    s, n = aspect_re.subn("(cfg.aspect==3 && ws_gameplay_latched)?(double)tw/h", s, count=1)
    changed |= bool(n)
    if not n and "(cfg.aspect==3 && ws_gameplay_latched)?(double)tw/h" not in s:
        raise ValueError("compute_dst aspect selection block not found")

    s, did = replace_function(s, "static void shade(int w,int h)", SHADE)
    changed |= did

    if "const uint32_t *s=&vdp.fb[y*stride];" not in s:
        raise ValueError("SDL shade does not read expanded VDP framebuffer stride")
    if "int tw=w+g_ws_margin*2;" not in s or "SDL_UpdateTexture(tex,NULL,outbuf,(tw)*4);" not in s:
        raise ValueError("SDL present path does not upload expanded texture width and pitch")
    if "int g_ws_margin = 0;" in s:
        raise ValueError("SDL still defines a duplicate g_ws_margin global")
    if "static int native_title_gameplay_hud_visible(void);" not in s:
        raise ValueError("widescreen title/gameplay gate declaration is missing")
    path.write_text(s, encoding="utf-8", newline="\n")
    return changed

def patch_config(path: Path) -> bool:
    s = path.read_text(encoding="utf-8")
    desired = "; aspect: 0 = 4:3 with black bars, 1 = native 10:7, 2 = stretch to window, 3 = TRUE WIDESCREEN (expanded level view)"
    lines = s.splitlines(); changed = False
    for i, line in enumerate(lines):
        if line.startswith("; aspect:"):
            if line != desired: lines[i] = desired; changed = True
            break
    else: lines.insert(0, desired); changed = True
    if not any(line.strip() == "aspect=3" for line in lines):
        for i, line in enumerate(lines):
            if line.startswith("aspect="): lines[i] = "aspect=3"; changed = True; break
    out = "\n".join(lines) + "\n"
    if out != s: path.write_text(out, encoding="utf-8", newline="\n")
    return out != s

def verify(root: Path) -> list[str]:
    problems=[]
    harness=(root/"runtime/harness.c").read_text(encoding="utf-8")
    vdp=(root/"runtime/vdp.c").read_text(encoding="utf-8")
    header=(root/"runtime/vdp.h").read_text(encoding="utf-8")
    sdl=(root/"runtime/sdl_main.c").read_text(encoding="utf-8")
    if harness.count(MARGIN_DECL)!=1: problems.append("harness must own exactly one g_ws_margin global")
    if "int md_coop_p2_active" not in harness: problems.append("co-op context flag missing; run after local co-op installer")
    if "uint32_t fb[480 * 240]" not in header: problems.append("VDP framebuffer is not 480x240")
    if vdp.count("extern int g_ws_margin")!=1: problems.append("VDP margin declaration missing or duplicated")
    for marker in (
        "int WW = W + margin * 2;",
        "draw_plane(y, pb, 1, WW);",
        "draw_window(y, pa + margin, W);",
        "draw_sprites(y, sp + margin, W);",
        "int screen_x = x - g_ws_margin;",
        "scroll_col > max_scroll_col",
    ):
        if marker not in vdp: problems.append("VDP renderer missing " + marker)
    if "draw_reborn_title_sprite" in vdp and "draw_reborn_title_sprite(y, sp + margin, W)" not in vdp:
        problems.append("VDP renderer no longer calls the centered Reborn title sprite layer")
    if "md_modern_timer_hud_this_frame" in vdp and ("pa[x + margin]" not in vdp or "sp[x + margin]" not in vdp):
        problems.append("Modern HUD mask does not account for expanded VDP row offset")
    if "extern int g_ws_margin" not in sdl: problems.append("SDL source does not use runtime-owned margin")
    for marker in ("md_vdp_frame_row(int y)", "md_vdp_copy_frame", "md_vdp_restore_frame", "ws_gameplay_latched", "void md_ws_begin_frame(void)"):
        if marker not in header + sdl: problems.append("SDL/VDP integration missing " + marker)
    if "vdp.fb[y*320]" in sdl or "vdp.fb[py*320]" in sdl:
        problems.append("fixed 320-pixel row addressing remains in title/menu overlays")
    if "(cfg.aspect==3 && ws_gameplay_latched)?(double)tw/h" not in sdl:
        problems.append("title/intro aspect is not kept at native 4:3")
    for marker in ("static int ws_title_menu_seen = 0;", "static int ws_title_start_pending = 0;", "static int ws_title_start_committed = 0;", "static int ws_title_start_waiting_for_hud = 0;", "ws_title_start_waiting_for_hud = 1;", "reborn_game_options_visible()", "if(native_title_menu_selection==0) ws_title_start_pending = 1;"):
        if marker not in sdl: problems.append("pre-load widescreen activation missing " + marker)
    if sdl.count("if(native_title_menu_selection==0) ws_title_start_pending = 1;") != 2:
        problems.append("expected keyboard and controller title START activation hooks")
    try:
        frame_start, frame_end = function_bounds(sdl, "void md_frame_hook(void)")
        frame_body = sdl[frame_start:frame_end]
        input_at = frame_body.find("native_menu_resume_guard=0;")
        post_input_updates = [
            match.start() for match in re.finditer(re.escape("ws_update();"), frame_body)
            if match.start() > input_at
        ]
        update_at = post_input_updates[0] if len(post_input_updates) == 1 else -1
        present_at = frame_body.rfind("SDL_RenderPresent(ren);")
        commit_at = frame_body.find("md_ws_begin_frame();", present_at)
        if input_at < 0 or len(post_input_updates) != 1 or update_at >= present_at or commit_at < present_at:
            problems.append("frame order must include exactly one post-input ws_update, old-frame present, then margin commit")
    except ValueError as exc:
        problems.append("frame-boundary widescreen commit could not be verified: " + str(exc))
    if "const uint32_t *s=&vdp.fb[y*stride];" not in sdl: problems.append("SDL shade does not read expanded framebuffer stride")
    title_signature = "static int reborn_title_logo_visible(void)"
    if title_signature in sdl:
        try:
            title_start, title_end = function_bounds(sdl, title_signature)
            title_body = sdl[title_start:title_end]
            if re.search(r"vdp\s*\.\s*fb\s*\[[^\]]+\]", title_body) and "vdp.fb[y*stride+g_ws_margin+x]" not in title_body:
                problems.append("Reborn title probe does not account for expanded framebuffer pitch")
        except ValueError as exc:
            problems.append("Reborn title probe could not be verified: " + str(exc))
    if "int tw=w+g_ws_margin*2;" not in sdl or "SDL_UpdateTexture(tex,NULL,outbuf,(tw)*4);" not in sdl:
        problems.append("SDL presenter does not upload expanded texture width/pitch")
    if "int g_ws_margin = 0;" in sdl: problems.append("SDL still defines a duplicate g_ws_margin")
    menu_state_decl = sdl.find("static int native_menu_state;")
    ws_update_decl = sdl.find("static void ws_update(void)")
    if menu_state_decl < 0 or ws_update_decl < 0 or menu_state_decl > ws_update_decl:
        problems.append("native menu state must be declared before ws_update()")
    return problems

def main(argv: list[str]) -> int:
    ap=argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("root", type=Path)
    args=ap.parse_args(argv[1:]); root=args.root
    paths=[root/"runtime"/x for x in ("harness.c","vdp.c","vdp.h","sdl_main.c")]+[root/"config.ini"]
    for p in paths:
        if not p.is_file(): print(f"ERROR: missing {p}", file=sys.stderr); return 1
    if args.verify:
        problems=verify(root)
        if problems:
            for p in problems: print("ERROR: "+p, file=sys.stderr)
            return 1
        print("Genesis widescreen baseline OK: expanded software VDP + SDL presentation")
        return 0
    try:
        steps=[
            ("harness",patch_harness,root/"runtime/harness.c"),
            ("vdp header",patch_vdp_header,root/"runtime/vdp.h"),
            ("vdp renderer",patch_vdp,root/"runtime/vdp.c"),
            ("SDL presentation",patch_sdl,root/"runtime/sdl_main.c"),
            ("config",patch_config,root/"config.ini"),
        ]
        result=[(name,fn(path)) for name,fn,path in steps]
        problems=verify(root)
        if problems:
            for p in problems: print("ERROR: "+p, file=sys.stderr)
            return 1
        for name, changed in result: print(f"{name}: {'updated' if changed else 'already current'}")
        return 0
    except (OSError,ValueError) as e:
        print("ERROR: "+str(e), file=sys.stderr); return 1

if __name__=="__main__":
    raise SystemExit(main(sys.argv))
