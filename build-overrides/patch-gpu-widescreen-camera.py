#!/usr/bin/env python3
"""Keep CPU camera/world coordinates canonical while protecting P1's camera in co-op.

Widescreen margins are now applied in the VDP display-space sampler. Do not
subtract the margin from $FFBC94/$FFBC96: game code also reads these words, so
changing them can shift gameplay/world calculations and collision behavior.
P1 owns the shared camera; P2 writes to those two shared words are discarded.
"""
from __future__ import annotations
import re
import sys
from pathlib import Path

ANCHOR = re.compile(
    r"void\s+bus_wr16\s*\(\s*uint32_t\s+a\s*,\s*uint16_t\s+v\s*\)\s*\{\s*a\s*&=\s*0xFFFFFF\s*;",
    re.MULTILINE,
)
SCROLL_COND = r"\(\s*a\s*==\s*0xFFBC94u?\s*\|\|\s*a\s*==\s*0xFFBC96u?\s*\)"
SAFE = re.compile(
    r"if\s*" + SCROLL_COND + r"\s*\{\s*"
    r"if\s*\(\s*md_coop_p2_active\s*\)\s*return\s*;\s*"
    r"\}"
)
OLD_BLOCKS = [
    re.compile(
        r"if\s*\(\s*!\s*md_coop_p2_active\s*&&\s*g_ws_margin\s*>\s*0\s*&&\s*" +
        SCROLL_COND + r"\s*\)\s*v\s*=\s*\(uint16_t\)\s*\(\s*\(int16_t\)\s*v\s*-\s*g_ws_margin\s*\)\s*;"
    ),
    re.compile(
        r"if\s*\(\s*g_ws_margin\s*>\s*0\s*&&\s*" + SCROLL_COND +
        r"\s*\)\s*v\s*=\s*\(uint16_t\)\s*\(\s*\(int16_t\)\s*v\s*-\s*g_ws_margin\s*\)\s*;"
    ),
    re.compile(
        r"if\s*\(\s*a\s*==\s*0xFFBC94u?\s*\|\|\s*a\s*==\s*0xFFBC96u?\s*\)\s*\{\s*"
        r"if\s*\(\s*md_coop_p2_active\s*\)\s*return\s*;\s*"
        r"if\s*\(\s*g_ws_margin\s*>\s*0\s*\)\s*"
        r"v\s*=\s*\(uint16_t\)\s*\(\s*\(int16_t\)\s*v\s*-\s*g_ws_margin\s*\)\s*;\s*\}"
    )
]
HOOK = """
  /* P1 owns the global camera. P2 must not mutate its shared scroll words. */
  if (a == 0xFFBC94u || a == 0xFFBC96u) {
      if (md_coop_p2_active) return;
  }
"""

def bounds(source: str) -> tuple[int, int, str]:
    if source.count("void bus_wr16") != 1:
        raise ValueError(f"expected one bus_wr16(), found {source.count('void bus_wr16')}")
    m = ANCHOR.search(source)
    if not m:
        raise ValueError("bus_wr16() memory-mask anchor not found")
    start = m.start()
    brace = source.find("{", start)
    depth = 0
    for i in range(brace, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return start, i + 1, source[start:i + 1]
    raise ValueError("unterminated bus_wr16()")

def transform(source: str) -> tuple[str, bool]:
    start, end, body = bounds(source)
    if "int md_coop_p2_active" not in source:
        raise ValueError("md_coop_p2_active missing; install co-op runtime first")
    safe = list(SAFE.finditer(body))
    if safe:
        if len(safe) != 1:
            raise ValueError("multiple P2 camera-write guards in bus_wr16()")
        if any(p.search(body) for p in OLD_BLOCKS):
            raise ValueError("old camera-offset code remains alongside the P2 guard")
        return source, False
    existing = []
    for pattern in OLD_BLOCKS:
        existing.extend(pattern.finditer(body))
    if len(existing) > 1:
        raise ValueError("multiple existing camera hooks in bus_wr16()")
    if existing:
        m = existing[0]
        body = body[:m.start()] + HOOK.strip() + body[m.end():]
    else:
        m = ANCHOR.search(source)
        body = body[:m.end() - start] + HOOK + body[m.end() - start:]
    if len(SAFE.findall(body)) != 1 or any(p.search(body) for p in OLD_BLOCKS):
        raise ValueError("failed to install one P2-only shared-camera guard")
    return source[:start] + body + source[end:], True

def verify(source: str) -> str | None:
    try:
        updated, _ = transform(source)
        _, _, body = bounds(source)
    except ValueError as exc:
        return str(exc)
    if updated != source:
        return "camera guard is not installed in the expected form"
    if len(SAFE.findall(body)) != 1 or any(p.search(body) for p in OLD_BLOCKS):
        return "expected one P2 guard and no camera-offset modification"
    return None

def main(argv: list[str]) -> int:
    verify_only = "--verify" in argv
    args = [a for a in argv[1:] if not a.startswith("--")]
    root = Path(args[0]) if args else Path(".")
    path = root / "runtime" / "harness.c"
    if not path.is_file():
        print("ERROR: runtime/harness.c not found", file=sys.stderr); return 1
    source = path.read_text(encoding="utf-8")
    if verify_only:
        problem = verify(source)
        if problem:
            print("ERROR: " + problem, file=sys.stderr); return 1
        print("Genesis camera guard OK: P1 world values unchanged; P2 shared-camera writes blocked")
        return 0
    try:
        updated, changed = transform(source)
    except ValueError as exc:
        print("ERROR: " + str(exc), file=sys.stderr); return 1
    if changed:
        path.write_text(updated, encoding="utf-8", newline="\n")
        print("Installed P2-only guard; P1 camera/world values remain unmodified.")
    else:
        print("P2-only camera guard already installed.")
    problem = verify(path.read_text(encoding="utf-8"))
    if problem:
        print("ERROR: " + problem, file=sys.stderr); return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
