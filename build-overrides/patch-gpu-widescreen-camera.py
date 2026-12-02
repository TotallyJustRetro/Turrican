#!/usr/bin/env python3
"""Install the P1-owned camera scroll rule for Genesis GPU widescreen.

Run after local co-op and expanded widescreen baseline installation.
P1 owns $FFBC94/$FFBC96: P1 writes receive the margin offset; P2 writes are
discarded rather than changing the shared P1 camera.
"""
from __future__ import annotations
import re
import sys
from pathlib import Path

ANCHOR = re.compile(
    r"void\\s+bus_wr16\\s*\\(\\s*uint32_t\\s+a\\s*,\\s*uint16_t\\s+v\\s*\\)\\s*\\{\\s*a\\s*&=\\s*0xFFFFFF\\s*;",
    re.MULTILINE,
)
SCROLL_COND = r"\\(\\s*a\\s*==\\s*0xFFBC94u?\\s*\\|\\|\\s*a\\s*==\\s*0xFFBC96u?\\s*\\)"
OLD_ASSIGN = r"v\\s*=\\s*\\(uint16_t\\)\\s*\\(\\s*\\(int16_t\\)\\s*v\\s*-\\s*g_ws_margin\\s*\\)\\s*;"
SAFE = re.compile(
    r"if\\s*" + SCROLL_COND + r"\\s*\\{\\s*"
    r"if\\s*\\(\\s*md_coop_p2_active\\s*\\)\\s*return\\s*;\\s*"
    r"if\\s*\\(\\s*g_ws_margin\\s*>\\s*0\\s*\\)\\s*" + OLD_ASSIGN + r"\\s*\\}"
)
OLD_SAFE_BLOCK = re.compile(
    r"if\\s*\\(\\s*!\\s*md_coop_p2_active\\s*&&\\s*g_ws_margin\\s*>\\s*0\\s*&&\\s*" +
    SCROLL_COND + r"\\s*\\)\\s*" + OLD_ASSIGN
)
LEGACY_BLOCK = re.compile(
    r"if\\s*\\(\\s*g_ws_margin\\s*>\\s*0\\s*&&\\s*" + SCROLL_COND + r"\\s*\\)\\s*" + OLD_ASSIGN
)
HOOK = """
  /* P1 owns the global camera. P2 must not mutate shared horizontal scroll. */
  if (a == 0xFFBC94u || a == 0xFFBC96u) {
      if (md_coop_p2_active) return;
      if (g_ws_margin > 0)
          v = (uint16_t)((int16_t)v - g_ws_margin);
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
    if "g_ws_margin" not in source:
        raise ValueError("g_ws_margin is missing from runtime/harness.c")
    if "int md_coop_p2_active" not in source:
        raise ValueError("md_coop_p2_active missing; install co-op runtime first")
    safe = list(SAFE.finditer(body))
    if safe:
        if len(safe) != 1:
            raise ValueError("multiple P2-safe widescreen hooks in bus_wr16()")
        return source, False
    old_safe = list(OLD_SAFE_BLOCK.finditer(body))
    legacy = list(LEGACY_BLOCK.finditer(body))
    if len(old_safe) + len(legacy) > 1:
        raise ValueError("multiple existing widescreen hooks in bus_wr16()")
    existing = old_safe or legacy
    if existing:
        m = existing[0]
        body = body[:m.start()] + HOOK.strip() + body[m.end():]
    else:
        m = ANCHOR.search(source)
        body = body[:m.end() - start] + HOOK + body[m.end() - start:]
    if len(SAFE.findall(body)) != 1:
        raise ValueError("failed to install exactly one P1-owned camera hook")
    return source[:start] + body + source[end:], True

def verify(source: str) -> str | None:
    try:
        updated, _ = transform(source)
        _, _, body = bounds(source)
    except ValueError as exc:
        return str(exc)
    if updated != source:
        return "camera hook is not installed in the expected P1-owned form"
    if len(SAFE.findall(body)) != 1 or OLD_SAFE_BLOCK.search(body) or LEGACY_BLOCK.search(body):
        return "expected one P2-blocking hook and no old camera hooks"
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
        print("Genesis camera hook OK: P1 margin applied; P2 shared-camera writes blocked")
        return 0
    try:
        updated, changed = transform(source)
    except ValueError as exc:
        print("ERROR: " + str(exc), file=sys.stderr); return 1
    if changed:
        path.write_text(updated, encoding="utf-8", newline="\\n")
        print("Installed P1-owned Genesis widescreen camera rule.")
    else:
        print("P1-owned Genesis widescreen camera rule already installed.")
    problem = verify(path.read_text(encoding="utf-8"))
    if problem:
        print("ERROR: " + problem, file=sys.stderr); return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
