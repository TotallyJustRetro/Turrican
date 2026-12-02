#!/usr/bin/env python3
"""Install the P1-only camera-scroll adjustment for the Genesis GPU widescreen path.

Run after patch-local-coop-runtime.py. The original PC-port correction offsets
writes to $FFBC94/$FFBC96. Since P2 executes through the same bus function, the
write must be suppressed while md_coop_p2_active is set.
"""
from __future__ import annotations
import re
import sys
from pathlib import Path

ANCHOR = re.compile(
    r"(?P<prefix>void\\s+bus_wr16\\s*\\(\\s*uint32_t\\s+a\\s*,\\s*uint16_t\\s+v\\s*\\)\\s*\\{\\s*a\\s*&=\\s*0xFFFFFF\\s*;)",
    re.MULTILINE,
)
SAFE = re.compile(
    r"if\\s*\\(\\s*!\\s*md_coop_p2_active\\s*&&\\s*g_ws_margin\\s*>\\s*0\\s*&&\\s*"
    r"\\(\\s*a\\s*==\\s*0xFFBC94u?\\s*\\|\\|\\s*a\\s*==\\s*0xFFBC96u?\\s*\\)\\s*\\)"
)
LEGACY = re.compile(
    r"if\\s*\\(\\s*g_ws_margin\\s*>\\s*0\\s*&&\\s*"
    r"\\(\\s*a\\s*==\\s*0xFFBC94u?\\s*\\|\\|\\s*a\\s*==\\s*0xFFBC96u?\\s*\\)\\s*\\)"
)
HOOK = """
  /* Widescreen camera applies to P1/global scroll only; P2 has its own actor context. */
  if (!md_coop_p2_active && g_ws_margin > 0 &&
      (a == 0xFFBC94u || a == 0xFFBC96u))
      v = (uint16_t)((int16_t)v - g_ws_margin);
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
    end = None
    for i in range(brace, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    if end is None:
        raise ValueError("unterminated bus_wr16()")
    return start, end, source[start:end]

def transform(source: str) -> tuple[str, bool]:
    start, end, body = bounds(source)
    if "g_ws_margin" not in source:
        raise ValueError("g_ws_margin is missing from runtime/harness.c")
    if "int md_coop_p2_active" not in source:
        raise ValueError("md_coop_p2_active missing; install co-op runtime first")
    if len(SAFE.findall(body)) == 1:
        return source, False
    if SAFE.search(body):
        raise ValueError("multiple safe widescreen hooks in bus_wr16()")
    legacy = list(LEGACY.finditer(body))
    if len(legacy) > 1:
        raise ValueError("multiple legacy widescreen hooks in bus_wr16()")
    if legacy:
        m = legacy[0]
        condition = "if (!md_coop_p2_active && g_ws_margin > 0 && (a == 0xFFBC94u || a == 0xFFBC96u))"
        body = body[:m.start()] + condition + body[m.end():]
    else:
        m = ANCHOR.search(source)
        body = body[:m.end() - start] + HOOK + body[m.end() - start:]
    if len(SAFE.findall(body)) != 1:
        raise ValueError("failed to install exactly one P1-only scroll hook")
    return source[:start] + body + source[end:], True

def verify(source: str) -> str | None:
    try:
        updated, _ = transform(source)
        _, _, body = bounds(source)
    except ValueError as exc:
        return str(exc)
    if updated != source:
        return "camera hook is not installed in the expected guarded form"
    if len(SAFE.findall(body)) != 1 or LEGACY.search(body):
        return "expected one guarded hook and no unguarded legacy hook"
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
        print("Genesis widescreen camera hook OK: primary-only; P2 excluded")
        return 0
    try:
        updated, changed = transform(source)
    except ValueError as exc:
        print("ERROR: " + str(exc), file=sys.stderr); return 1
    if changed:
        path.write_text(updated, encoding="utf-8", newline="\\n")
        print("Installed co-op-safe Genesis widescreen camera adjustment.")
    else:
        print("Co-op-safe Genesis widescreen camera adjustment already installed.")
    problem = verify(path.read_text(encoding="utf-8"))
    if problem:
        print("ERROR: " + problem, file=sys.stderr); return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
