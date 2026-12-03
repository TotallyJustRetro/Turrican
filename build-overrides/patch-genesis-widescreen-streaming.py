#!/usr/bin/env python3
"""Shift only the map-streaming look-ahead, not the game's stored camera state.

The game's tilemap streamer f_DAF6 reads P1's horizontal scroll words
$FFBC94/$FFBC96 and uses them to select the VDP map data to upload. Apply the
widescreen margin to those local read values only. The RAM words themselves
remain unchanged for physics, collision and other game logic.
"""
from __future__ import annotations
import argparse
import re
import sys
from pathlib import Path

HOOKS = {
    "0xFFFFBC94u": "uint32_t v=RD16(s); if(!md_coop_p2_active) v=(v - (uint32_t)g_ws_margin) & 0xFFFFu;",
    "0xFFFFBC96u": "uint32_t v=RD16(s); if(!md_coop_p2_active) v=(v - (uint32_t)g_ws_margin) & 0xFFFFu;",
}

def function_bounds(source: str, signature: str) -> tuple[int, int]:
    # Generated recomp sources declare each f_XXXX routine before its body.
    # Match only the definition (signature followed by an opening brace).
    definition = re.compile(re.escape(signature) + r"\s*\{")
    matches = list(definition.finditer(source))
    if len(matches) != 1:
        raise ValueError(f"expected one definition of {signature}, found {len(matches)}")
    start = matches[0].start()
    brace = matches[0].end() - 1
    depth = 0
    for i in range(brace, len(source)):
        if source[i] == "{": depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0: return start, i + 1
    raise ValueError(f"unterminated function definition {signature}")


def transform(source: str) -> tuple[str,bool]:
    declarations = []
    if "extern int g_ws_margin;" not in source:
        declarations.append("extern int g_ws_margin; /* display-only margin for VDP map streaming */")
    if "extern int md_coop_p2_active;" not in source:
        declarations.append("extern int md_coop_p2_active; /* P2 uses the native shared camera */")
    changed = bool(declarations)
    if declarations:
        lines = source.splitlines(keepends=True)
        include_positions = [i for i,line in enumerate(lines) if line.lstrip().startswith("#include ")]
        if not include_positions:
            raise ValueError("recomp_gen.c include section not found")
        at = include_positions[-1] + 1
        lines[at:at] = ["\n"] + [line + "\n" for line in declarations]
        source = "".join(lines)
    if source.count("extern int g_ws_margin;") != 1 or source.count("extern int md_coop_p2_active;") != 1:
        raise ValueError("duplicate widescreen/co-op declarations in recomp_gen.c")

    start,end=function_bounds(source,"static void f_DAF6(M68K *c)")
    fn=source[start:end]
    for address,replacement in HOOKS.items():
        plain_read = re.compile(
            rf"uint32_t\s+s\s*=\s*{re.escape(address)}\s*;\s*"
            r"uint32_t\s+v\s*=\s*RD16\(s\)\s*;(?!\s*if\s*\(\s*!md_coop_p2_active\s*\))"
        )
        matches=list(plain_read.finditer(fn))
        if len(matches)==1:
            m=matches[0]
            original=m.group(0)
            new=original[:original.index("uint32_t v")] + replacement
            fn=fn[:m.start()]+new+fn[m.end():]
            changed=True
        elif len(matches)==0:
            expected = re.compile(
                rf"uint32_t\s+s\s*=\s*{re.escape(address)}\s*;\s*"
                r"uint32_t\s+v\s*=\s*RD16\(s\)\s*;\s*"
                r"if\s*\(\s*!md_coop_p2_active\s*\)\s*"
                r"v\s*=\s*\(\s*v\s*-\s*\(uint32_t\)g_ws_margin\s*\)\s*&\s*0xFFFFu\s*;"
            )
            if not expected.search(fn):
                raise ValueError(f"{address} P1-only map-stream read anchor missing or already altered unexpectedly")
        else:
            raise ValueError(f"multiple {address} map-stream reads found in f_DAF6")
    source=source[:start]+fn+source[end:]
    return source,changed

def verify(source: str) -> str | None:
    if source.count("extern int g_ws_margin;")!=1:
        return "expected exactly one g_ws_margin declaration"
    if source.count("extern int md_coop_p2_active;")!=1:
        return "expected exactly one md_coop_p2_active declaration"
    try:
        start,end=function_bounds(source,"static void f_DAF6(M68K *c)")
    except ValueError as exc:
        return str(exc)
    fn=source[start:end]
    p1_adjustment = re.compile(
        r"uint32_t\s+s\s*=\s*(0xFFFFBC94u|0xFFFFBC96u)\s*;\s*"
        r"uint32_t\s+v\s*=\s*RD16\(s\)\s*;\s*"
        r"if\s*\(\s*!md_coop_p2_active\s*\)\s*"
        r"v\s*=\s*\(\s*v\s*-\s*\(uint32_t\)g_ws_margin\s*\)\s*&\s*0xFFFFu\s*;"
    )
    matches=list(p1_adjustment.finditer(fn))
    if len(matches)!=2:
        return "both map-stream reads must apply margin only during P1 execution"
    if {m.group(1) for m in matches} != set(HOOKS):
        return "P1-only map-stream adjustment must cover both native camera addresses"
    # Writes to these words elsewhere in the game remain legitimate. Only the
    # local values read by f_DAF6 are adjusted by this patch.
    return None

def main(argv: list[str]) -> int:
    ap=argparse.ArgumentParser()
    ap.add_argument("--verify",action="store_true")
    ap.add_argument("root",type=Path)
    args=ap.parse_args(argv[1:])
    path=args.root/"recomp_gen.c"
    if not path.is_file():
        print("ERROR: recomp_gen.c not found",file=sys.stderr); return 1
    source=path.read_text(encoding="utf-8")
    if args.verify:
        problem=verify(source)
        if problem:
            print("ERROR: "+problem,file=sys.stderr); return 1
        print("Widescreen map streaming OK: only local f_DAF6 reads are offset")
        return 0
    try:
        updated,changed=transform(source)
    except ValueError as exc:
        print("ERROR: "+str(exc),file=sys.stderr); return 1
    problem=verify(updated)
    if problem:
        print("ERROR: "+problem,file=sys.stderr); return 1
    if changed:
        path.write_text(updated,encoding="utf-8",newline="\n")
        print("Installed map-stream-only widescreen look-ahead.")
    else:
        print("Map-stream-only widescreen look-ahead already installed.")
    return 0

if __name__=="__main__":
    raise SystemExit(main(sys.argv))
