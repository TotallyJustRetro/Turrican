#!/usr/bin/env python3
"""Widen the actual Genesis background row builder for the expanded viewport.

The runtime report identifies f_507E as the level/background tilemap uploader.
Its native path emits 22 longwords (88 bytes) into each of two row buffers.
That covers 44 8-pixel tiles, which leaves the newly exposed widescreen edges
unpopulated. In widescreen mode this patch emits 32 longwords (128 bytes) per
row, fills the complete 64-column Genesis name-table row, moves the second
scratch buffer from $FFDD76 to $FFDD9E, and moves the source map origin left by
ceil(g_ws_margin / 16) 16-pixel map cells. The 4:3 path retains its original
22-entry/88-byte layout.

The previous attempted f_DD0E patch was incorrect: f_DD0E is a generic 10-bit
mask helper, not the level-map builder. This installer removes that obsolete
hook from already-patched working trees.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

MAP_SIGNATURE = "static void f_507E(M68K *c)"
OLD_HELPER_SIGNATURE = "static void f_DD0E(M68K *c)"
HSCROLL_SIGNATURE = "static void f_DAF6(M68K *c)"

ORIGINAL_DD0E = (
    "uint32_t v=(D(0)&0xFFFFFFFFu); "
    "uint32_t r=((v&0x3FFu)&0xFFFFFFFFu); "
    "fl_logic(c,r,32); DSET(0,32,r);"
)
OLD_DD0E_PATCH = re.compile(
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

OFFSET_PATCHED = re.compile(
    r"L_5080:\\s*\\{\\s*RT_POLL\\(0x5080\\);\\s*"
    r"DSET\\(0,16,op_shift\\(c,0,0,D\\(0\\)&0xFFFFu,4,16\\)\\);\\s*"
    r"if\\s*\\(\\s*g_ws_margin\\s*>\\s*0\\s*\\)\\s*\\{\\s*"
    r"uint32_t\\s+map_margin\\s*=\\s*\\(\\s*\\(uint32_t\\)g_ws_margin\\s*\\+\\s*15u\\s*\\)\\s*/\\s*16u\\s*;\\s*"
    r"DSET\\(0,16,\\(\\(D\\(0\\)&0xFFFFu\\)-map_margin\\)&0xFFFFu\\);\\s*\\}"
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
    return 0 if margin_pixels <= 0 else (margin_pixels + 15) // 16

def row_bytes(margin_pixels: int) -> int:
    return 128 if margin_pixels > 0 else 88

def _insert_margin_declaration(source: str) -> tuple[str, bool]:
    if source.count("extern int g_ws_margin;") > 1:
        raise ValueError("duplicate g_ws_margin declarations in recomp_gen.c")
    if "extern int g_ws_margin;" in source:
        return source, False
    lines = source.splitlines(keepends=True)
    include_positions = [i for i, line in enumerate(lines) if line.lstrip().startswith("#include ")]
    if not include_positions:
        raise ValueError("recomp_gen.c include section not found")
    at = include_positions[-1] + 1
    lines[at:at] = ["\n", "extern int g_ws_margin; /* widened background row builder */\n"]
    return "".join(lines), True

def _remove_obsolete_dd0e_hook(source: str) -> tuple[str, bool]:
    try:
        start, end = function_bounds(source, OLD_HELPER_SIGNATURE)
    except ValueError:
        return source, False
    fn = source[start:end]
    updated, count = OLD_DD0E_PATCH.subn(ORIGINAL_DD0E, fn, count=1)
    if count:
        source = source[:start] + updated + source[end:]
        return source, True
    if "g_ws_margin" in fn or "md_coop_p2_active" in fn:
        raise ValueError("unexpected partial widescreen modification remains in f_DD0E")
    return source, False

def _restore_legacy_hscroll(source: str) -> tuple[str, bool]:
    try:
        start, end = function_bounds(source, HSCROLL_SIGNATURE)
    except ValueError:
        return source, False
    fn = source[start:end]
    updated, count = LEGACY_HSCROLL.subn(
        lambda m: f"uint32_t {m.group('name')}=RD16({m.group('src')});",
        fn
    )
    if count:
        return source[:start] + updated + source[end:], True
    if "g_ws_margin" in fn:
        raise ValueError("unexpected widescreen offset remains in f_DAF6 HScroll helper")
    return source, False

def patch_live_streaming(source: str) -> tuple[str, bool]:
    """Widen the two native-width f_50EA callers and their staging buffers.

    f_50EA already supports a 32-entry loop (f_9DD4 uses one). The gameplay
    callers f_4EE2 and f_A114 still pass 22 entries. The per-level scratch
    block is kept within its original 304-byte reservation: row buffers start
    at offsets 0 and 128, while the f_518E 64-byte scratch buffers stay at
    offsets 176 and 240. The latter overlap the second row buffer only across
    sequential f_518E/f_50EA calls.
    """
    changed = False

    alloc_signature = "static void f_4E52(M68K *c)"
    start, end = function_bounds(source, alloc_signature)
    fn = source[start:end]
    original_stride = re.compile(
        r"uint32_t\s+e\s*=\s*A\(3\)\s*\+\s*\(int32_t\)\s*88\s*;\s*A\(3\)\s*=\s*e\s*;"
    )
    matches = list(original_stride.finditer(fn))
    if len(matches) == 2:
        replacements = [
            "uint32_t e=A(3)+(int32_t)128; A(3)=e;",
            "uint32_t e=A(3)+(int32_t)48; A(3)=e;",
        ]
        for match, replacement in reversed(list(zip(matches, replacements))):
            fn = fn[:match.start()] + replacement + fn[match.end():]
        source = source[:start] + fn + source[end:]
        changed = True
    else:
        start, end = function_bounds(source, alloc_signature)
        fn = source[start:end]
        strides = re.findall(
        r"uint32_t\s+e\s*=\s*A\(3\)\s*\+\s*\(int32_t\)\s*(128|48)\s*;\s*A\(3\)\s*=\s*e\s*;",
            fn
        )
        if strides != ["128", "48"]:
            raise ValueError("f_4E52 must place 128-byte row buffers at offsets 0/128 and retain f_518E scratch at offsets 176/240")

    # The initial f_507E preload already shifts its source origin left by
    # ceil(g_ws_margin / 16) map cells. The live horizontal and vertical
    # refresh helpers must use the same origin or their next update replaces
    # the correctly loaded edge with data from the native 4:3 window.
    for signature, label, address in (
        ("static void f_50EA(M68K *c)", "L_50F2", "50F2"),
        ("static void f_518E(M68K *c)", "L_5196", "5196"),
    ):
        start, end = function_bounds(source, signature)
        fn = source[start:end]
        original = re.compile(
            rf"({label}:\s*\{{\s*RT_POLL\(0x{address}\);\s*"
            r"DSET\(0,16,op_shift\(c,0,0,D\(0\)&0xFFFFu,4,16\)\);\s*\})"
        )
        patched = (
            "if(g_ws_margin>0) { "
            "uint32_t map_margin=((uint32_t)g_ws_margin+15u)/16u; "
            "DSET(0,16,((D(0)&0xFFFFu)-map_margin)&0xFFFFu); "
            "}"
        )
        patched_count = fn.count(patched)
        matches = list(original.finditer(fn))
        if patched_count == 1:
            # Already installed: leave this helper byte-for-byte unchanged.
            continue
        if patched_count > 1:
            raise ValueError(f"{signature} contains duplicate live map-origin adjustments")
        if len(matches) != 1:
            raise ValueError(f"{signature} live map origin must use the same left margin as f_507E")
        match = matches[0]
        fn = fn[:match.end()] + " " + patched + fn[match.end():]
        source = source[:start] + fn + source[end:]
        changed = True

    for signature, label, address in (
        ("static void f_4EE2(M68K *c)", "L_4FC8", "4FC8"),
        ("static void f_A114(M68K *c)", "L_A146", "A146"),
    ):
        start, end = function_bounds(source, signature)
        fn = source[start:end]
        original = re.compile(
            rf"({label}:\s*\{{\s*RT_POLL\(0x{address}\);\s*)"
            r"D\(3\)=\(uint32_t\)\(int32_t\)\(int8_t\)22;\s*"
            r"fl_logic\(c,D\(3\),32\);"
        )
        patched = (
            "D(3)=(uint32_t)(int32_t)(int8_t)(g_ws_margin>0?32:22);"
        )
        matches = list(original.finditer(fn))
        if len(matches) == 1:
            match = matches[0]
            replacement = (
                match.group(1)
                + patched
                + " fl_logic(c,D(3),32);"
            )
            fn = fn[:match.start()] + replacement + fn[match.end():]
            source = source[:start] + fn + source[end:]
            changed = True
        elif fn.count(patched) != 1:
            raise ValueError(f"{signature} must request 32 f_50EA entries in widescreen and 22 in native 4:3")
    return source, changed


def transform(source: str) -> tuple[str, bool]:
    changed = False

    source, did = _remove_obsolete_dd0e_hook(source)
    changed |= did
    source, did = _restore_legacy_hscroll(source)
    changed |= did

    # The obsolete f_DD0E and f_DAF6 hooks may have been the only users of the
    # old co-op declaration. Remove it only when nothing else references it.
    if source.count("md_coop_p2_active") == 1:
        source = re.sub(
            r"(?m)^\s*extern int md_coop_p2_active;[^\n]*\n",
            "",
            source,
            count=1
        )
        changed = True

    source, did = _insert_margin_declaration(source)
    changed |= did

    start, end = function_bounds(source, MAP_SIGNATURE)
    fn = source[start:end]

    offset_original = re.compile(
        r"(L_5080:\\s*\\{\\s*RT_POLL\\(0x5080\\);\\s*"
        r"DSET\\(0,16,op_shift\\(c,0,0,D\\(0\\)&0xFFFFu,4,16\\)\\);)"
    )
    offset_patched = (
        "if(g_ws_margin>0) { "
        "uint32_t map_margin=((uint32_t)g_ws_margin+15u)/16u; "
        "DSET(0,16,((D(0)&0xFFFFu)-map_margin)&0xFFFFu); "
        "}"
    )
    m = offset_original.search(fn)
    if m and fn.count(offset_patched) == 0:
        fn = fn[:m.end()] + " " + offset_patched + fn[m.end():]
        changed = True
    elif fn.count(offset_patched) != 1 or not OFFSET_PATCHED.search(fn):
        raise ValueError("f_507E must subtract the widescreen margin after converting to 16-pixel map cells")

    count_original = re.compile(
        r"D\(1\)=\(uint32_t\)\(int32_t\)\(int8_t\)21;\s*fl_logic\(c,D\(1\),32\);"
    )
    count_patched = re.compile(
        r"D\(1\)=\(uint32_t\)\(int32_t\)\(int8_t\)\(g_ws_margin>0\?31:21\);\s*"
        r"fl_logic\(c,D\(1\),32\);"
    )
    m = count_original.search(fn)
    if m:
        fn = fn[:m.start()] + (
            "D(1)=(uint32_t)(int32_t)(int8_t)(g_ws_margin>0?31:21); "
            "fl_logic(c,D(1),32);"
        ) + fn[m.end():]
        changed = True
    elif not count_patched.search(fn):
        raise ValueError("f_507E 22-column DBRA loop count not found")

    stride_original = re.compile(r"uint32_t\s+d\s*=\s*A\(3\)\s*\+\s*\(int32_t\)\s*88\s*;")
    stride_patched = re.compile(
        r"uint32_t\s+d\s*=\s*A\(3\)\s*\+\s*\(int32_t\)\(g_ws_margin>0\?128:88\)\s*;"
    )
    m = stride_original.search(fn)
    if m:
        fn = fn[:m.start()] + "uint32_t d=A(3)+(int32_t)(g_ws_margin>0?128:88);" + fn[m.end():]
        changed = True
    elif not stride_patched.search(fn):
        raise ValueError("f_507E second-row staging-buffer offset not found")

    size_original = re.compile(
        r"D\(0\)=\(uint32_t\)\(int32_t\)\(int8_t\)88;\s*fl_logic\(c,D\(0\),32\);"
    )
    size_patched = re.compile(
        r"D\(0\)=\(g_ws_margin>0\?128u:88u\);\s*fl_logic\(c,D\(0\),32\);"
    )
    size_matches = list(size_original.finditer(fn))
    if len(size_matches) == 2:
        for m in reversed(size_matches):
            fn = fn[:m.start()] + "D(0)=(g_ws_margin>0?128u:88u); fl_logic(c,D(0),32);" + fn[m.end():]
        changed = True
    elif len(size_matches) == 0 and len(list(size_patched.finditer(fn))) == 2:
        pass
    else:
        raise ValueError("f_507E must contain exactly two row-buffer DMA lengths")

    second_original = re.compile(r"uint32_t\s+e\s*=\s*0xFFFFDD76u\s*;\s*A\(0\)\s*=\s*e\s*;")
    second_patched = re.compile(
        r"uint32_t\s+e\s*=\s*0xFFFFDD1Eu\s*\+\s*\(\s*g_ws_margin\s*>\s*0\s*\?\s*128u\s*:\s*88u\s*\)\s*;\s*A\(0\)\s*=\s*e\s*;"
    )
    m = second_original.search(fn)
    if m:
        fn = fn[:m.start()] + "uint32_t e=0xFFFFDD1Eu+(g_ws_margin>0?128u:88u); A(0)=e;" + fn[m.end():]
        changed = True
    elif not second_patched.search(fn):
        raise ValueError("f_507E second staging-buffer base address not found")

    source = source[:start] + fn + source[end:]

    source, did = patch_live_streaming(source)
    changed |= did
    return source, changed

def verify(source: str) -> str | None:
    try:
        start, end = function_bounds(source, MAP_SIGNATURE)
        hstart, hend = function_bounds(source, HSCROLL_SIGNATURE)
        dstart, dend = function_bounds(source, OLD_HELPER_SIGNATURE)
        alloc_start, alloc_end = function_bounds(source, "static void f_4E52(M68K *c)")
        level_start, level_end = function_bounds(source, "static void f_4EE2(M68K *c)")
        menu_start, menu_end = function_bounds(source, "static void f_A114(M68K *c)")
        row_start, row_end = function_bounds(source, "static void f_50EA(M68K *c)")
        col_start, col_end = function_bounds(source, "static void f_518E(M68K *c)")
    except ValueError as exc:
        return str(exc)

    if source.count("extern int g_ws_margin;") != 1:
        return "expected exactly one g_ws_margin declaration in recomp_gen.c"
    fn = source[start:end]
    if not OFFSET_PATCHED.search(fn):
        return "f_507E must subtract the widescreen margin after converting to 16-pixel map cells"
    if not re.search(r"D\(1\)=\(uint32_t\)\(int32_t\)\(int8_t\)\(g_ws_margin>0\?31:21\);", fn):
        return "f_507E does not select 32 columns for widescreen"
    if fn.count("D(0)=(g_ws_margin>0?128u:88u);") != 2:
        return "f_507E must size both row-buffer DMA transfers"
    if not re.search(r"A\(3\)\+\(int32_t\)\(g_ws_margin>0\?128:88\)", fn):
        return "f_507E second row buffer does not use the dynamic row stride"
    if not re.search(r"0xFFFFDD1Eu\+\(g_ws_margin>0\?128u:88u\)", fn):
        return "f_507E second row buffer base is not moved for widescreen"
    if "g_ws_margin" in source[hstart:hend]:
        return "f_DAF6 HScroll values must remain native; renderer applies display-space offset"
    if "g_ws_margin" in source[dstart:dend] or "md_coop_p2_active" in source[dstart:dend]:
        return "f_DD0E generic 10-bit helper must remain unmodified"
    if "extern int md_coop_p2_active;" in source and source.count("md_coop_p2_active") == 1:
        return "stale md_coop_p2_active declaration remains after obsolete helper removal"

    allocator = source[alloc_start:alloc_end]
    if "uint32_t e=A(3)+(int32_t)128; A(3)=e;" not in allocator or "uint32_t e=A(3)+(int32_t)48; A(3)=e;" not in allocator:
        return "f_4E52 must use 128-byte row spacing and keep f_518E scratch at offsets 176/240"
    for body, name in ((source[level_start:level_end], "f_4EE2"), (source[menu_start:menu_end], "f_A114")):
        if "D(3)=(uint32_t)(int32_t)(int8_t)(g_ws_margin>0?32:22);" not in body:
            return f"{name} live background update must select 32 entries in widescreen"
    live_origin_patch = (
        "if(g_ws_margin>0) { uint32_t map_margin=((uint32_t)g_ws_margin+15u)/16u; "
        "DSET(0,16,((D(0)&0xFFFFu)-map_margin)&0xFFFFu); }"
    )
    if source[row_start:row_end].count(live_origin_patch) != 1:
        return "f_50EA live horizontal refresh does not share f_507E's left-shifted map origin"
    if source[col_start:col_end].count(live_origin_patch) != 1:
        return "f_518E live vertical refresh does not share f_507E's left-shifted map origin"
    wide_end = 0xFFDD1E + 304
    if wide_end > 0xFFDE4E:
        return "widescreen row buffers exceed the reserved tilemap staging region"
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
        print("Genesis background rows OK: full 64-column preload and origin-aligned live updates are installed")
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
        print("Installed full-width preload and origin-aligned live background streaming for widescreen.")
    else:
        print("Full-width f_507E background rows already installed.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
