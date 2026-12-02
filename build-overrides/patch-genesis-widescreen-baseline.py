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

def patch_vdp_header(path: Path) -> bool:
    s = path.read_text(encoding="utf-8")
    old = "uint32_t fb[320 * 240];"
    new = "uint32_t fb[480 * 240]; /* expanded H40 viewport, up to 160 extra pixels */"
    if new in s: return False
    if s.count(old) != 1: raise ValueError("vdp.h framebuffer declaration is not expected 320x240 form")
    path.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
    return True

def patch_vdp(path: Path) -> bool:
    s = path.read_text(encoding="utf-8"); changed = False
    decl = "extern int g_ws_margin; /* defined in harness.c */"
    anchor = "static const int DIM[4] = {32, 64, 32, 128};"
    if decl not in s:
        if s.count(anchor) != 1: raise ValueError("vdp.c DIM insertion anchor not found uniquely")
        s = s.replace(anchor, anchor + "\n\n" + decl, 1); changed = True
    elif s.count(decl) != 1: raise ValueError("duplicate g_ws_margin declarations in vdp.c")
    s, did = replace_function(s, "void vdp_render_line(int y)", VDP_RENDER_LINE); changed |= did
    path.write_text(s, encoding="utf-8", newline="\n")
    return changed

def patch_sdl(path: Path) -> bool:
    s = path.read_text(encoding="utf-8"); changed = False
    own = "int g_ws_margin = 0;   /* extra pixels each side; 0 = off */"
    ext = "extern int g_ws_margin;   /* defined in harness.c; set here when widescreen is active */"
    if own in s: s = s.replace(own, ext, 1); changed = True
    elif ext not in s: raise ValueError("SDL widescreen margin definition not found")
    elif s.count(ext) != 1: raise ValueError("duplicate SDL g_ws_margin declarations")
    s, did = replace_function(s, "static void shade(int w,int h)", SHADE); changed |= did
    probe_new_expr = "vdp.fb[y*stride+g_ws_margin+x]"
    title_signature = "static int reborn_title_logo_visible(void)"
    probe_pattern = re.compile(r"vdp\s*\.\s*fb\s*\[[^\]]+\]")
    if title_signature in s:
        title_start, title_end = function_bounds(s, title_signature)
        title = s[title_start:title_end]
        probe_matches = list(probe_pattern.finditer(title))
        if probe_new_expr in title:
            pass
        elif probe_matches:
            if len(probe_matches) != 1:
                raise ValueError("Reborn title probe has multiple VDP framebuffer reads")
            probe_old = probe_matches[0].group(0)
            brace = title.find("{")
            if brace < 0:
                raise ValueError("Reborn title probe function has no opening brace")
            indent = re.search(r"(?m)^([ \t]*)\S", title[brace + 1:])
            body_indent = indent.group(1) if indent else "    "
            if "int stride=vdp.width+g_ws_margin*2;" not in title:
                title = title[:brace + 1] + "\n" + body_indent + "int stride=vdp.width+g_ws_margin*2;" + title[brace + 1:]
            title = title.replace(probe_old, probe_new_expr, 1)
            s = s[:title_start] + title + s[title_end:]
            changed = True
        elif probe_new_expr not in title:
            print("WARNING: Reborn title helper has no recognizable VDP framebuffer read; leaving optional logo detection untouched.")
    else:
        # A renamed title helper is supported by locating the legacy native-pitch
        # expression and then patching the C function that contains it.
        legacy_pattern = re.compile(
            r"vdp\s*\.\s*fb\s*\[\s*\(*\s*y\s*\*\s*[^+\])]+\s*\+\s*x\s*\)*\s*\]"
        )
        match = legacy_pattern.search(s)
        if match:
            title_start, title_end = function_containing(s, match.group(0))
            title = s[title_start:title_end]
            brace = title.find("{")
            if brace < 0:
                raise ValueError("renamed title probe function has no opening brace")
            indent = re.search(r"(?m)^([ \t]*)\S", title[brace + 1:])
            body_indent = indent.group(1) if indent else "    "
            if "int stride=vdp.width+g_ws_margin*2;" not in title:
                title = title[:brace + 1] + "\n" + body_indent + "int stride=vdp.width+g_ws_margin*2;" + title[brace + 1:]
            title = title.replace(match.group(0), probe_new_expr, 1)
            s = s[:title_start] + title + s[title_end:]
            changed = True
        elif probe_new_expr not in s:
            print("WARNING: optional title-logo scan not found; gameplay widescreen remains enabled.")

    if "int tw = base_width + g_ws_margin * 2;" not in s: raise ValueError("SDL texture allocation must use active VDP width plus margins")
    if "int tw=w+g_ws_margin*2;" not in s or "SDL_UpdateTexture(tex,NULL,outbuf,(tw)*4);" not in s:
        raise ValueError("SDL present path must upload expanded texture width and pitch")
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
    for marker in ("int WW = W + margin * 2;", "draw_plane(y, pb, 1, WW);", "draw_window(y, pa + margin, W);", "draw_sprites(y, sp + margin, W);"):
        if marker not in vdp: problems.append("VDP renderer missing " + marker)
    if "extern int g_ws_margin" not in sdl: problems.append("SDL source does not use runtime-owned margin")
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
