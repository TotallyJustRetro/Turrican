# Genesis GPU widescreen integration

**Branch:** `feature/genesis-gpu-widescreen-coop`  
**Status:** experimental; isolated from `main` and the stable co-op baseline.

## Source of truth and destination

The supplied December 2 original WindowsPort source is used as the behavioral reference for its corrected expanded-camera widescreen implementation. Its code is not transplanted wholesale.

The destination is the optional **Genesis GPU VDP renderer** installed by `build-overrides/gpu-payload`. The SDL renderer preference (`auto`, `opengl`, or `direct3d11`) is only the final presentation backend. This work does not modify the Direct3D 11 renderer-selection path.

## Widescreen behavior

The corrected feature is a coordinated change across three layers:

1. **Shared camera margin and CPU bus.** `g_ws_margin` is owned by `runtime/harness.c` and is set by the existing SDL window-geometry calculation. Writes to `$FFBC94` and `$FFBC96` subtract that margin so the game scrolls into the additional level columns. In co-op this is guarded by `!md_coop_p2_active`; P2 actor execution shares the same bus entry point and must not change P1's global camera.
2. **Expanded VDP rendering.** The VDP buffer grows to 480×240. Plane A/B render across `W + 2 * margin`, sampling screen coordinates relative to the native viewport so the original 4:3 center is unchanged. Per-16-pixel VSRAM lookups clamp to the nearest valid H32/H40 edge column. The native-width window plane, sprites, Reborn logo sprite and modern HUD hooks remain centered. The software VDP path is retained as fallback.
3. **Expanded SDL/GPU presentation.** The existing menu/pause source is preserved. The shade/presentation step reads the expanded VDP stride instead of drawing black bars, and the title-logo probe uses the same stride. The Genesis GPU shader upgrade gets the same margin and 480-wide output buffer; it does not apply a second camera offset.

The Windows test package sets `aspect=3` (WIDESCREEN). Intro logos, title screens and title/menu scenes stay in their original centered 4:3 composition. The expanded margin latches on only after the gameplay HUD is detected; the title/intro presentation uses 4:3 until then. The margin is applied at the next VDP frame boundary so row pitch and texture size remain synchronized. The default window opens at 960×720 (4:3), which produces zero extra margin; resize wider than 4:3 or use fullscreen on a widescreen display to reveal the extra level area. GPU mode remains **OFF by default** and can be enabled separately for testing.

## Build order

Co-op runtime → expanded widescreen baseline → P1-only camera offset → base Genesis GPU VDP renderer → expanded GPU renderer. The camera patch requires the P2 context flag from the co-op patch. The GPU upgrade requires the base GPU block. The sprite atlas remains disabled due to the known P2-only generation-selection regression.

## Validation and limits

- Seven camera tests cover installation, legacy-hook migration, idempotency, missing co-op context, ambiguous bus-function rejection, preservation of P1 world/camera values, and discarding P2 writes to the shared camera words.
- Seven baseline regression tests cover expanded framebuffer/plane output, native window/sprite centering, preservation of Reborn/Modern VDP hooks, display-space sampling and VSRAM edge clamping, centered UI row helpers and full-width pause backdrops, gameplay-only widescreen latching, renderer-selection preservation and idempotency. Together with seven camera/co-op tests, the combined 14-test CI job passes.
- The SDL title-logo probe is patched inside the actual `reborn_title_logo_visible()` function, using the expanded row pitch and margin.
- The latest completed renderer run passed 1,496/1,496 GPU assertions, both GPU glue suites, and 120 actual-software-VDP pixel-parity cases with zero mismatches.
- The patched current encrypted build-kit baseline plus the supplied menu source passed GCC C syntax validation locally (no errors; existing style/unused-parameter warnings remain).
- No live Windows gameplay validation is claimed. Before merge, verify H32/H40, several window sizes/margins, level scrolling and transitions, sprites at both edges, P1/P2 movement, and software fallback with GPU OFF and GPU ON.
