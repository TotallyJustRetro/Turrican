# Genesis GPU widescreen integration

**Branch:** `feature/genesis-gpu-widescreen-coop`  
**Status:** experimental; isolated from `main` and the stable co-op baseline.

## Source of truth and destination

The supplied December 2 original WindowsPort source is used as the behavioral reference for its corrected expanded-camera widescreen implementation. Its code is not transplanted wholesale.

The destination is the optional **Genesis GPU VDP renderer** installed by `build-overrides/gpu-payload`. The SDL renderer preference (`auto`, `opengl`, or `direct3d11`) is only the final presentation backend. This work does not modify the Direct3D 11 renderer-selection path.

## Widescreen behavior

The corrected feature is a coordinated change across three layers:

1. **Shared camera margin and CPU bus.** `g_ws_margin` is owned by `runtime/harness.c` and is set by the existing SDL window-geometry calculation. The game's CPU camera values at `$FFBC94` and `$FFBC96` remain native; the display margin is applied in the VDP sampler and the local background-map lookup only. P2 writes to the shared camera words are blocked so P1 retains the shared camera.
2. **Expanded VDP rendering.** The VDP buffer grows to 480×240. Plane A/B render across `W + 2 * margin`, sampling screen coordinates relative to the native viewport so the original 4:3 center is unchanged. Per-16-pixel VSRAM lookups clamp to the nearest valid H32/H40 edge column. The native-width window plane, sprites, Reborn logo sprite and modern HUD hooks remain centered. The software VDP path is retained as fallback. In the game-side uploader, `f_507E` builds two horizontal name-table rows: the normal path writes 22 longwords (88 bytes) per row, while widescreen writes 32 longwords (128 bytes) to cover all 64 Genesis tile columns.
3. **Expanded SDL/GPU presentation.** The existing menu/pause source is preserved. The shade/presentation step reads the expanded VDP stride instead of drawing black bars, and the title-logo probe uses the same stride. The Genesis GPU shader upgrade gets the same margin and 480-wide output buffer; it does not apply a second camera offset.

The Windows test package sets `aspect=3` (WIDESCREEN). Intro logos, title screens and title/menu scenes stay in their original centered 4:3 composition. The expanded margin latches on only after the gameplay HUD is detected; the title/intro presentation uses 4:3 until then. The margin is applied at the next VDP frame boundary so row pitch and texture size remain synchronized. The default window opens at 960×720 (4:3), which produces zero extra margin; resize wider than 4:3 or use fullscreen on a widescreen display to reveal the extra level area. GPU mode remains **OFF by default** and can be enabled separately for testing.

## Runtime edge-loading diagnosis

The full-width `f_507E` initialization uploader alone did not fix the user's left/right edge loading report. The live row-update routines `f_50EA` and `f_518E` also consume width/count parameters and caller-owned scratch buffers. Do not increase their row widths until their actual runtime `D2` source stride, `D3` count and buffer pointers are confirmed; `f_50EA` writes longword rows while `f_518E` uses a separate smaller buffer pair.

A read-only diagnostic patch logs these values and the start of the source row to `MegaTurrican-ws-stream-trace.txt` beside the running executable. This build is for measurement only, not a final visual fix.

## Build order

Co-op runtime → expanded widescreen baseline → full-width `f_507E` background rows → P2-only shared-camera guard → base Genesis GPU VDP renderer → expanded GPU renderer. In widescreen, `f_507E` shifts only its local map X origin by `ceil(g_ws_margin / 16)` cells, changes its DBRA loop from 22 to 32 entries, expands both staging buffers from 88 to 128 bytes, and leaves the CPU camera/HScroll values unchanged. The two 128-byte buffers occupy `$FFDD1E-$FFDE1D`, before the next scratch block at `$FFDE4E`. The sprite atlas remains disabled due to the known P2-only generation-selection regression.

## Validation and limits

- Seven camera tests cover installation, legacy-hook migration, idempotency, missing co-op context, ambiguous bus-function rejection, preservation of P1 world/camera values, and discarding P2 writes to the shared camera words.
- Seven baseline tests cover expanded framebuffer/plane output, native window/sprite centering, preservation of Reborn/Modern VDP hooks, display-space sampling and VSRAM edge clamping, centered UI row helpers and full-width pause backdrops, gameplay-only widescreen latching, renderer-selection preservation and idempotency.
- Nine map-row tests cover the real `f_507E` builder, 22-to-32-entry widening, left-origin look-ahead, dynamic 88/128-byte buffers, preservation of the native 4:3 path, cleanup of the previous incorrect `f_DD0E` and HScroll hooks, shared staging-buffer bounds, idempotency and safe failure on unknown source layouts. The combined CI test job currently reports 24 tests passing.
- The SDL title-logo probe is patched inside the actual `reborn_title_logo_visible()` function, using the expanded row pitch and margin.
- The latest completed renderer run passed 1,496/1,496 GPU assertions, both GPU glue suites, and 120 actual-software-VDP pixel-parity cases with zero mismatches.
- The patched current encrypted build-kit baseline plus the supplied menu source passed GCC C syntax validation locally (no errors; existing style/unused-parameter warnings remain).
- No live Windows gameplay validation is claimed. Before merge, verify H32/H40, several window sizes/margins, level scrolling and transitions, sprites at both edges, P1/P2 movement, and software fallback with GPU OFF and GPU ON.
