#!/usr/bin/env python3
"""Preload both widescreen edges in the game's real level-map builder.

f_DD0E converts 16x16-pixel level-map cells into VDP tilemap data. Its D0
coordinate is a 10-bit world-map cell index and the source lookup multiplies
it by 16 bytes (D0 << 4). Move only that local lookup origin left by enough
whole map cells to cover the viewport margin. This does not write camera RAM,
change HScroll registers, or alter collision/world coordinates.
"""
from __future__ import annotations
import argparse
import re
import sys
from pathlib import Path

TARGET_SIGNATURE = "static void f_DD0E(M68K *c)"
MAP_COORD = re.compile(
    r"uint32_t\s+v\s*=\s*\(\s*D\(0\)\s*&\s*0xFFFFFFFFu\s*\)\s*;\s*"
    r"uint32_t\s+r\s*=\s*\(\s*\(\s*v\s*&\s*0x3FFu\s*\)\s*&\s*0xFFFFFFFFu\s*\)\s*;\s*"
    r"fl_logic\(c,\s*r,\s*32\)\s*;\s*"
    r"DSET\(0,\s*32,\s*r\)\s*;"
)
PATCHED_COORD = re.compile(
    r"uint32_t\s+v\s*=\s*\(\s*D\(0\)\s*&\s*0xFFFFFFFFu\s*\)\s*;\s*"
    r"uint32_t\s+r\s*=\s*\(\s*v\s*&\s*0x3FFu\s*\)\s*;\s*"
    r"if\s*\(\s*!md_coop_p2_active\s*&&\s*g_ws_margin\s*>\s*0\s*\)\s*\{\s*"
    r"uint32_t\s+map_margin\s*=\s*\(\s*\(\s*uint32_t\s*\)\s*g_ws_margin\s*\+\s*15u\s*\)\s*/\s*16u\s*;\s*"
    r"r\s*=\s*\(\s*r\s*-\s*map_margin\s*\)\s*&\s*0x3FFu\s*;\s*"
    r"\}\s*"
    r"fl_logic\(c,\s*r,\s*32\)\s*;\s*"
    r"DSET\(0,\s*32,\s*r\)\s*;"
)
LEGACY_HSCROLL = re.compile(
    r"uint32_t\s+(?P<name>[A-Za-z_]\w*)\s*=\s*RD16\((?P<src>[A-Za-z_]\w*)\)\s*;\s*"
    r"if\s*\(\s*!md_coop_p2_active\s*\)\s*"
    r"(?P=name)\s*=\s*\(\s*(?P=name)\s*-\s*\(uint32_t\)g_ws_margin\s*\)\s*&\s*0xFFFFu\s*;"
)

def function_bounds(source: str, signature: str) -> tuple[int, int]:
    definition = re.compile(re.escape(signature) + r"\s*\{")
    matches = list(definition.finditer(source))
    if len(matches) != 1:
        raise ValueError(f"expected one definition of {signature}, found {len(matches)}")
    start = matches[0].start()
    brace = matches[0].end() - 1
    depth = 0
    for i in range(brace, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return start, i + 1
    raise ValueError(f"unterminated function definition {signature}")

def margin_cells(margin_pixels: int) -> int:
    if margin_pixels <= 0:
        return 0
    return (margin_pixels + 15) // 16

def _insert_declarations(source: str) -> tuple[str, bool]:
    declarations = []
    if "extern int g_ws_margin;" not in source:
        declarations.append("extern int g_ws_margin; /* display-only level-map look-ahead */")
    if "extern int md_coop_p2_active;" not in source:
        declarations.append("extern int md_coop_p2_active; /* keep P2 world coordinates native */")
    if not declarations:
        if source.count("extern int g_ws_margin;") != 1 or source.count("extern int md_coop_p2_active;") != 1:
            raise ValueError("duplicate widescreen/co-op declarations in recomp_gen.c")
        return source, False

    lines = source.splitlines(keepends=True)
    include_positions = [i for i, line in enumerate(lines) if line.lstrip().startswith("#include ")]
    if not include_positions:
        raise ValueError("recomp_gen.c include section not found")
    at = include_positions[-1] + 1
    lines[at:at] = ["\n"] + [line + "\n" for line in declarations]
    updated = "".join(lines)
    if updated.count("extern int g_ws_margin;") != 1 or updated.count("extern int md_coop_p2_active;") != 1:
        raise ValueError("duplicate widescreen/co-op declarations in recomp_gen.c")
    return updated, True

def transform(source: str) -> tuple[str, bool]:
    source, changed = _insert_declarations(source)

    # Fail on an unknown/missing level-map builder before checking optional
    # migration from the old HScroll patch.
    start, end = function_bounds(source, TARGET_SIGNATURE)
    fn = source[start:end]

    # Undo the earlier HScroll-table offset in f_DAF6, if this source tree
    # was already patched by an older local build. The renderer applies its
    # display-space margin itself, so the HScroll table must stay native.
    da_start, da_end = function_bounds(source, "static void f_DAF6(M68K *c)")
    da_fn = source[da_start:da_end]
    da_fn2, legacy_count = LEGACY_HSCROLL.subn(lambda m: f"uint32_t {m.group('name')}=RD16({m.group('src')});", da_fn)
    if legacy_count:
        source = source[:da_start] + da_fn2 + source[da_end:]
        changed = True

    # Ensure the actual level-map function is targeted, not the separate
    # HScroll table helper f_DAF6.
    da_start, da_end = function_bounds(source, "static void f_DAF6(M68K *c)")
    da_fn = source[da_start:da_end]
    if "g_ws_margin" in da_fn:
        raise ValueError("legacy widescreen margin must not be applied to f_DAF6 HScroll values")

    # The legacy migration above can shorten f_DAF6, which appears before
    # f_DD0E in generated source. Recompute byte offsets before replacing it.
    start, end = function_bounds(source, TARGET_SIGNATURE)
    fn = source[start:end]

    original = MAP_COORD.search(fn)
    patched = PATCHED_COORD.search(fn)
    if original:
        replacement = (
            "uint32_t v=(D(0)&0xFFFFFFFFu);\n"
            "  uint32_t r=(v&0x3FFu);\n"
            "  if(!md_coop_p2_active && g_ws_margin>0) {\n"
            "      uint32_t map_margin=((uint32_t)g_ws_margin+15u)/16u;\n"
            "      r=(r-map_margin)&0x3FFu;\n"
            "  }\n"
            "  fl_logic(c,r,32);\n"
            "  DSET(0,32,r);"
        )
        fn = fn[:original.start()] + replacement + fn[original.end():]
        changed = True
    elif not patched:
        raise ValueError("f_DD0E 10-bit level-map X lookup anchor not found")

    source = source[:start] + fn + source[end:]
    return source, changed

def verify(source: str) -> str | None:
    try:
        start, end = function_bounds(source, TARGET_SIGNATURE)
        da_start, da_end = function_bounds(source, "static void f_DAF6(M68K *c)")
    except ValueError as exc:
        return str(exc)
    if source.count("extern int g_ws_margin;") != 1:
        return "expected exactly one g_ws_margin declaration"
    if source.count("extern int md_coop_p2_active;") != 1:
        return "expected exactly one md_coop_p2_active declaration"
    fn = source[start:end]
    if len(list(PATCHED_COORD.finditer(fn))) != 1:
        return "f_DD0E must contain one P1-only 16-pixel map-cell look-ahead"
    if MAP_COORD.search(fn):
        return "native f_DD0E map-coordinate lookup remains unshifted"
    if "g_ws_margin" in source[da_start:da_end]:
        return "f_DAF6 HScroll table values must remain unmodified"
    return None

def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("root", type=Path)
    args = ap.parse_args(argv[1:])
    path = args.root / "recomp_gen.c"
    if not path.is_file():
        print("ERROR: recomp_gen.c not found", file=sys.stderr)
        return 1
    source = path.read_text(encoding="utf-8")
    if args.verify:
        problem = verify(source)
        if problem:
            print("ERROR: " + problem, file=sys.stderr)
            return 1
        print("VDP map streaming OK: f_DD0E preloads both edges; camera/HScroll RAM stays native")
        return 0
    try:
        updated, changed = transform(source)
    except ValueError as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 1
    problem = verify(updated)
    if problem:
        print("ERROR: " + problem, file=sys.stderr)
        return 1
    if changed:
        path.write_text(updated, encoding="utf-8", newline="\n")
        print("Installed symmetric level-map look-ahead in f_DD0E.")
    else:
        print("Symmetric level-map look-ahead already installed.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
