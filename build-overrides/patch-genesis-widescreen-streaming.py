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
    "0xFFFFBC94u": "uint32_t v=(RD16(s) - (uint32_t)g_ws_margin) & 0xFFFFu;",
    "0xFFFFBC96u": "uint32_t v=(RD16(s) - (uint32_t)g_ws_margin) & 0xFFFFu;",
}

def function_bounds(source: str, signature: str) -> tuple[int, int]:
    if source.count(signature) != 1:
        raise ValueError(f"expected one {signature}, found {source.count(signature)}")
    start=source.index(signature)
    brace=source.find("{",start)
    if brace<0: raise ValueError(f"opening brace missing for {signature}")
    depth=0
    for i in range(brace,len(source)):
        if source[i]=="{": depth+=1
        elif source[i]=="}":
            depth-=1
            if depth==0: return start,i+1
    raise ValueError(f"unterminated function {signature}")

def transform(source: str) -> tuple[str,bool]:
    if "extern int g_ws_margin;" not in source:
        anchor='#include "m68k_rt.h"'
        if source.count(anchor)!=1:
            raise ValueError("recomp_gen.c m68k_rt.h include anchor not found uniquely")
        source=source.replace(anchor,anchor+"\n\nextern int g_ws_margin; /* display-only margin for VDP map streaming */",1)
        changed=True
    else:
        changed=False
        if source.count("extern int g_ws_margin;")!=1:
            raise ValueError("duplicate g_ws_margin declarations in recomp_gen.c")

    start,end=function_bounds(source,"static void f_DAF6(M68K *c)")
    fn=source[start:end]
    for address,replacement in HOOKS.items():
        pattern=re.compile(
            rf"uint32_t\s+s\s*=\s*{re.escape(address)}\s*;\s*"
            r"uint32_t\s+v\s*=\s*RD16\(s\)\s*;"
        )
        matches=list(pattern.finditer(fn))
        if len(matches)==1:
            m=matches[0]
            original=m.group(0)
            new=original[:original.index("uint32_t v")] + replacement
            fn=fn[:m.start()]+new+fn[m.end():]
            changed=True
        elif len(matches)==0:
            expected=rf"uint32_t\s+s\s*=\s*{re.escape(address)}\s*;\s*{re.escape(replacement)}"
            if not re.search(expected,fn):
                raise ValueError(f"{address} map-stream read anchor missing or already altered unexpectedly")
        else:
            raise ValueError(f"multiple {address} map-stream reads found in f_DAF6")
    if fn==source[start:end] and "extern int g_ws_margin;" in source:
        changed=False
    source=source[:start]+fn+source[end:]
    return source,changed

def verify(source: str) -> str | None:
    if source.count("extern int g_ws_margin;")!=1:
        return "expected exactly one g_ws_margin declaration"
    try:
        start,end=function_bounds(source,"static void f_DAF6(M68K *c)")
    except ValueError as exc:
        return str(exc)
    fn=source[start:end]
    for address in HOOKS:
        if fn.count(address)!=1:
            return f"expected exactly one {address} use inside f_DAF6"
        if fn.count("(RD16(s) - (uint32_t)g_ws_margin) & 0xFFFFu")<2:
            return "both map-stream reads must apply the local display margin"
    # No global bus/RAM write is introduced; only the local values consumed by
    # the map-transfer routine are offset.
    if "WR16(0xFFFFBC94" in source or "WR16(0xFFFFBC96" in source:
        return "unexpected direct shared-camera write found"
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
