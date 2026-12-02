# Claude handoff — GPU widescreen integration

Use `GPU-WIDESCREEN-HANDOFF.md` as the source of truth for expected behavior and current validation limits.

## Goal

Port the original PC port's expanded-background widescreen behavior into the current co-op branch's optional GPU renderer. Widescreen must reveal more scenery at the sides; it must not stretch the original image or change the Genesis-native 256/320-pixel playfield.

## Work sequence

1. Create a separate experimental branch from the current co-op branch. Preserve a backup and do not modify the stable co-op baseline.
2. Inspect the real branch before editing: `runtime/vdp.c`, `runtime/vdp.h`, `runtime/harness.c`, `runtime/sdl_main.c`, generated game code, GPU VDP glue, and the sprite-atlas glue.
3. Port the widened GPU renderer implementation described in `GPU-WIDESCREEN-HANDOFF.md`. Upgrade the existing 320-wide renderer in place; do not leave duplicate buffers, copy loops, or hooks.
4. Reuse `g_ws_margin`; preserve native H32/H40 dimensions; render background planes across the added columns; keep sprites and the window centered on the native field.
5. Copy all 64 VSRAM entries and preserve the original software CRAM conversion behavior.
6. Keep GPU OFF by default. Unsupported display modes and GL failures must leave the software-rendered frame intact.
7. Adapt atlas buffer dimensions/row stride only after the widened renderer is installed. Keep the atlas OFF; fix the known P2-only generation-alignment regression before any enablement.
8. Build the actual Windows x64 target and record the workflow run, build artifact, and installer verification.
9. Test live gameplay: H32/H40, 224/240 lines, 0/32/60/80-pixel margins, window resize, aspect switching, level scrolling, jumping, firing, camera transitions, and two-player positioning.
10. Compare GPU verify output to the software frame. Investigate every mismatch before testing GPU ON.

## Acceptance criteria

- H40 output width = `320 + 2 * margin`; H32 output width = `256 + 2 * margin`.
- At a 60-pixel margin, H40 = 440 pixels and H32 = 376 pixels.
- Extra background columns are visible on both sides.
- Original 256/320-pixel game field remains centered and undistorted.
- Sprites, window, player positions, and camera behavior remain correct.
- GPU OFF has no GL initialization or framebuffer changes.
- GPU verify has no unexplained mismatches in supported modes.
- Unsupported modes and GL failures fall back safely.
- Co-op baseline remains untouched.
- Atlas stays disabled until its generation-selection tests pass.

Do not claim the Windows build, live gameplay, or a speedup succeeded without evidence. Report renderer tests, Windows build, in-game behavior, and atlas status separately.
