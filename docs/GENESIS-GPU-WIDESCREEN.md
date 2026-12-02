# Genesis GPU widescreen integration

**Branch:** `feature/genesis-gpu-widescreen-coop`  
**Status:** experimental, isolated from `main` and the stable co-op baseline.

## Source of truth and destination

The December 2 WindowsPort source supplied by the user is the behavioral reference for the corrected original-port widescreen behavior. Its changes are not copied wholesale into the new renderer.

The destination is the optional **Genesis GPU VDP renderer** installed by `build-overrides/gpu-payload`. The SDL renderer preference (`auto`, `opengl`, or `direct3d11`) is only the final SDL presentation backend. This work does not modify the Direct3D 11 renderer-selection path.

## Two parts of the widescreen behavior

1. **Camera scroll adjustment in the emulated game bus.** The original fix adjusts primary/global scroll writes to `$FFBC94` and `$FFBC96` by the active widescreen margin. The co-op integration installs this after the local co-op runtime and guards it with `!md_coop_p2_active`. P2 actor execution shares the same `bus_wr16()` entry point, so P2 writes must not change the global P1 camera.
2. **Expanded Genesis GPU VDP output.** The widened shader keeps native H32/H40 VDP width (256/320 pixels), renders Plane A/B across the widened output, and centers the window plane and sprites on the native playfield. The margin is passed from the existing widescreen geometry to the GPU snapshot. The scroll offset is applied in the bus write once; the shader must not subtract the margin a second time.

The test build sets `aspect=3` (WIDESCREEN). The original runtime window opens at 960×720, so at that 4:3 size the calculated margin is zero; resize the game window wider than 4:3 or use fullscreen on a widescreen display to reveal the extra columns. The margin is calculated from the window geometry. GPU mode remains OFF by default and can be tested separately.

## Build order

The Windows workflow installs the co-op actor first, then the P1-only camera offset, then the base Genesis GPU VDP renderer, then its widened-output upgrade. This order is intentional: the camera patch requires the co-op context flag, and the widened GPU installer upgrades the base GPU implementation in place.

## Validation and limits

- Six focused camera-patch tests cover installation, legacy-hook guarding, idempotency, missing co-op context, ambiguity rejection, and P1-only arithmetic semantics.
- The GPU renderer test payload exercises renderer assertions, GPU glue, and pixel parity against the software VDP reference.
- The uploaded WindowsPort source passed a GCC C syntax check after the widened GPU renderer was installed and the P2-context guard was represented in the harness. Only the existing `FONT5` initializer warning remained.
- No live Windows gameplay validation is claimed here. Confirm H32 and H40, multiple margins and window sizes, scrolling through level transitions, P1/P2 movement, enemy/projectile visibility at both edges, and the renderer's software fallback before considering merge.
- The optional sprite atlas remains disabled due to its known P2-only generation-selection regression. This widescreen work does not attempt to fix or enable it.
