#!/usr/bin/env python3
"""Add read-only runtime tracing for Genesis widescreen background streaming.

This diagnostic does not alter game state, scroll registers, transfer counts,
or memory layout. It records the live source stride, requested row widths,
source pointers, and staging-buffer addresses for f_507E, f_50EA and f_518E.
The game writes MegaTurrican-ws-stream-trace.txt beside its working directory.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

TRACE_DECL = (
    "extern void md_ws_stream_trace(uint32_t site, uint32_t d0, uint32_t d1, "
    "uint32_t d2, uint32_t d3, uint32_t a0, uint32_t a1, uint32_t a2, "
    "uint32_t a3, uint32_t a6);"
)

TRACE_HELPER = r'''
/* Diagnostic only: no emulated registers or RAM are modified. */
void md_ws_stream_trace(uint32_t site, uint32_t d0, uint32_t d1,
                        uint32_t d2, uint32_t d3, uint32_t a0,
                        uint32_t a1, uint32_t a2, uint32_t a3,
                        uint32_t a6) {
    static FILE *trace_file;
    static unsigned counts[3][2];
    unsigned slot, limit;
    if (site == 0x507Eu) { slot = 0; limit = 96; }
    else if (site == 0x50EAu) { slot = 1; limit = 192; }
    else if (site == 0x518Eu) { slot = 2; limit = 192; }
    else return;

    unsigned wide = g_ws_margin > 0 ? 1u : 0u;
    if (counts[slot][wide] >= limit) return;

    if (!trace_file) {
        char trace_path[1024];
        const char *temp_dir = getenv("TEMP");
        if (temp_dir && *temp_dir)
            snprintf(trace_path, sizeof(trace_path), "%s\\MegaTurrican-ws-stream-trace.txt", temp_dir);
        else
            snprintf(trace_path, sizeof(trace_path), "MegaTurrican-ws-stream-trace.txt");
        trace_file = fopen(trace_path, "w");
        if (!trace_file) return;
        fprintf(trace_file,
            "Genesis widescreen stream trace; read-only; output=%s\n"
            "Records per site: f_507E=96, f_50EA=192, f_518E=192, "
            "separate native and widescreen counters\n", trace_path);
    }

    counts[slot][wide]++;
    fprintf(trace_file,
        "frame=%ld site=%04X n=%u mode=%s margin=%d "
        "D0=%08X D1=%08X D2=%08X D3=%08X "
        "A0=%08X A1=%08X A2=%08X A3=%08X A6=%08X",
        frame, (unsigned)site, counts[slot][wide],
        wide ? "widescreen" : "native", g_ws_margin,
        d0, d1, d2, d3, a0, a1, a2, a3, a6);

    if (a6 && (site == 0x50EAu || site == 0x518Eu)) {
        uint32_t b0 = bus_rd32(a6 + 34u);
        uint32_t b1 = bus_rd32(a6 + 38u);
        uint32_t b2 = bus_rd32(a6 + 42u);
        uint32_t b3 = bus_rd32(a6 + 46u);
        fprintf(trace_file,
            " BUF34=%08X BUF38=%08X BUF42=%08X BUF46=%08X",
            b0, b1, b2, b3);
    }

    /* Snapshot the start of the source row-index stream. */
    if (a0) {
        unsigned sample = (unsigned)(d3 & 0xFFFFu);
        if (sample > 40u) sample = 40u;
        fprintf(trace_file, " SRC[0:%u]=", sample);
        for (unsigned i = 0; i < sample; ++i)
            fprintf(trace_file, "%02X", bus_rd8((a0 + i) & 0xFFFFFFu));
    }
    fputc('\n', trace_file);
    fflush(trace_file);
}
'''

def function_bounds(source: str, signature: str) -> tuple[int, int]:
    pattern = re.compile(re.escape(signature) + r"\s*\{")
    matches = list(pattern.finditer(source))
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
    raise ValueError(f"unterminated function {signature}")

def patch_harness(path: Path) -> bool:
    source = path.read_text(encoding="utf-8")
    if "void md_ws_stream_trace(" in source:
        if "MegaTurrican-ws-stream-trace.txt" not in source:
            raise ValueError("unexpected existing md_ws_stream_trace implementation")
        return False
    anchor = re.compile(r"\bint\s+g_ws_margin\s*=\s*0\s*;")
    matches = list(anchor.finditer(source))
    if len(matches) != 1:
        raise ValueError(f"harness g_ws_margin definition not found uniquely (found {len(matches)})")
    match = matches[0]
    source = source[:match.end()] + "\n" + TRACE_HELPER + source[match.end():]
    path.write_text(source, encoding="utf-8", newline="\n")
    return True

def patch_recomp(path: Path) -> bool:
    source = path.read_text(encoding="utf-8")
    changed = False
    if "extern void md_ws_stream_trace(" not in source:
        anchor = "extern int g_ws_margin;"
        if source.count(anchor) != 1:
            raise ValueError("recomp_gen.c g_ws_margin declaration not found uniquely")
        source = source.replace(anchor, anchor + "\n" + TRACE_DECL, 1)
        changed = True
    elif source.count("extern void md_ws_stream_trace(") != 1:
        raise ValueError("duplicate md_ws_stream_trace declarations")

    sites = [
        ("static void f_507E(M68K *c)", "L_507E: { RT_POLL(0x507E);",
         "md_ws_stream_trace(0x507Eu,D(0),D(1),D(2),D(3),A(0),A(1),A(2),A(3),A(6));"),
        ("static void f_50EA(M68K *c)", "L_5108: { RT_POLL(0x5108);",
         "md_ws_stream_trace(0x50EAu,D(0),D(1),D(2),D(3),A(0),A(1),A(2),A(3),A(6));"),
        ("static void f_518E(M68K *c)", "L_51AE: { RT_POLL(0x51AE);",
         "md_ws_stream_trace(0x518Eu,D(0),D(1),D(2),D(3),A(2),A(0),A(1),A(3),A(6));"),
    ]
    for signature, marker, call in sites:
        start, end = function_bounds(source, signature)
        fn = source[start:end]
        if call in fn:
            continue
        if fn.count(marker) != 1:
            raise ValueError(f"{signature} trace insertion point not found uniquely")
        fn = fn.replace(marker, marker + " " + call, 1)
        source = source[:start] + fn + source[end:]
        changed = True

    path.write_text(source, encoding="utf-8", newline="\n")
    return changed

def verify(root: Path) -> str | None:
    try:
        harness = (root / "runtime" / "harness.c").read_text(encoding="utf-8")
        recomp = (root / "recomp_gen.c").read_text(encoding="utf-8")
        if harness.count("void md_ws_stream_trace(") != 1:
            return "expected one trace helper in runtime/harness.c"
        if "MegaTurrican-ws-stream-trace.txt" not in harness:
            return "trace helper does not write the expected file"
        if recomp.count("extern void md_ws_stream_trace(") != 1:
            return "expected one trace helper declaration in recomp_gen.c"
        expected = [
            ("static void f_507E(M68K *c)", "md_ws_stream_trace(0x507Eu"),
            ("static void f_50EA(M68K *c)", "md_ws_stream_trace(0x50EAu"),
            ("static void f_518E(M68K *c)", "md_ws_stream_trace(0x518Eu"),
        ]
        for signature, marker in expected:
            start, end = function_bounds(recomp, signature)
            if recomp[start:end].count(marker) != 1:
                return f"{signature} must contain exactly one read-only trace call"
        return None
    except (OSError, ValueError) as exc:
        return str(exc)

def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("root", type=Path)
    args = ap.parse_args(argv[1:])
    harness = args.root / "runtime" / "harness.c"
    recomp = args.root / "recomp_gen.c"
    if not harness.is_file() or not recomp.is_file():
        print("ERROR: runtime/harness.c or recomp_gen.c not found", file=sys.stderr)
        return 1
    if args.verify:
        problem = verify(args.root)
        if problem:
            print("ERROR: " + problem, file=sys.stderr)
            return 1
        print("Widescreen stream diagnostics verified: f_507E, f_50EA, f_518E")
        return 0
    try:
        c1 = patch_harness(harness)
        c2 = patch_recomp(recomp)
    except ValueError as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 1
    problem = verify(args.root)
    if problem:
        print("ERROR: " + problem, file=sys.stderr)
        return 1
    print("Installed read-only Genesis stream diagnostics." if (c1 or c2)
          else "Genesis stream diagnostics already installed.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
