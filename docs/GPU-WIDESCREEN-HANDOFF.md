# Mega Turrican — GPU Widescreen Handoff

**Status:** experimental handoff; not merged and not yet validated in the Windows game.

This work ports the original Windows port's *expanded-background* widescreen behavior into the optional GPU VDP renderer. It is not image stretching and it does not change the Genesis-native H32/H40 mode.

## Intended behavior

- Reuse the existing software widescreen margin (`g_ws_margin`).
- Preserve the native VDP width: 320 pixels in H40 and 256 pixels in H32.
- Render Plane A/B across the expanded output width, up to 480 pixels.
- Keep the window plane and sprites centered in the original native playfield, matching the original software renderer.
- Keep source VDP row stride and expanded presentation row stride distinct.
- Copy all 64 VSRAM entries into the GPU snapshot.
- Use the original software renderer's exact 8-step CRAM channel conversion table.
- Preserve software fallback for unsupported modes and GL failures.
- Keep GPU mode OFF by default; do not create a GL context while disabled.

At a 60-pixel margin per side, expected output widths are 440 pixels for H40 and 376 pixels for H32.

## Validation performed in the handoff package

- GPU renderer/reference tests: 1,496 assertions passed.
- Original software renderer parity: 120 randomized H32/H40 cases, several heights and margins, zero pixel mismatches.
- GPU glue tests: H40 440-pixel and H32 376-pixel outputs; mode-off, verify, snapshot, fallback, and context-failure checks passed.
- AddressSanitizer and UndefinedBehaviorSanitizer passed the renderer, glue, and actual-software-renderer parity suites.
- Installer smoke test passed against a stand-in project; `--verify` and repeat installation were clean.
- Whole-port C syntax checks passed. One pre-existing excess-initializer warning in `runtime/sdl_main.c:289` remains.

## Atlas status — do not enable

The optional atlas adapter was updated for the widened 480×240 buffer and row stride, but it must remain OFF.

A permanent regression scenario exposes a generation-selection ambiguity: if P2 changes pose while P1 remains stationary and the SAT bytes remain identical, the selector can choose a newer atlas generation even though VRAM still holds the older generation. The current regression suite records 9,253 passing assertions and 1 failing assertion. This must be fixed before atlas mode is enabled.

The current atlas captures original Bren graphics; Crimson Red Knight art is a separate future task.

## Not yet verified

- No Windows executable was built from this handoff.
- No live gameplay session has been tested.
- No performance improvement is claimed. The GPU path still reads pixels back to the CPU.
- The stable co-op branch has not been changed.

## Integration package

The complete handoff package prepared for this work contains:

- `patches/patch-gpu-renderer-widescreen.py`
- `patches/patch-gpu-atlas-widescreen.py` (optional; keep disabled)
- Renderer, glue, atlas, and original-VDP parity test sources
- Stand-in integration fixtures and test logs
- Original normal/widescreen reference screenshots

The copied Windows SDL2 runtime distribution is intentionally not added to the repository. Use the package's source patches and test fixtures to integrate the change into the current co-op branch; do not copy the entire reference distribution into the build.

## Test procedure for the next integration

1. Start from a separate experimental branch based on the current co-op work. Preserve the stable co-op baseline.
2. Inspect the actual branch's `runtime/vdp.c`, `runtime/vdp.h`, `runtime/harness.c`, `runtime/sdl_main.c`, generated game code, GPU glue, and atlas glue.
3. Install the widened GPU renderer patch and run its `--verify` check.
4. First test with GPU mode OFF and the original software widescreen enabled. Confirm software widescreen is unchanged.
5. Test GPU `verify` at H40/H32, 224/240 lines, margins 0/32/60/80, and after aspect/window changes.
6. Test GPU `on` only after verify mode is clean. Check side scenery, centered sprites/window, player positions, camera behavior, and co-op.
7. Keep the atlas disabled until the P2-only generation regression is fixed and tested against the actual ROM-derived data.
8. Do not merge until a Windows build and live-game test are recorded.

See `CLAUDE-GPU-WIDESCREEN-HANDOFF.md` for the step-by-step integration instructions.

## Repository test-branch integration

The real installer is stored in `build-overrides/gpu-widescreen-payload/part-00.b64` through `part-03.b64`. The Windows workflow reconstructs it at build time, validates the reconstructed source SHA-256 (`14eaf666d4fbf6c97ac84ecb845afdaa892b4f5b5a5b76199de4c01ec4e73119`), installs it immediately after the Stage 2 GPU renderer, and runs the installer's `--verify` check against the decrypted project.

The workflow runs only from the experimental `feature/gpu-widescreen-handoff` branch (or when manually dispatched there); the stable co-op branch and `main` are not changed. The resulting Windows build is for testing only. GPU mode remains OFF by default, so the existing software renderer remains the runtime default.

## GitHub branch validation (December 2, 2026)

- Windows x64 build #702 completed successfully on `feature/gpu-widescreen-handoff`: the GPU renderer install, expanded-widescreen upgrade and post-install verification passed; the native game core compiled; portable launcher packaging, Windows package assembly, and package-content verification passed; the `MegaTurrican-Windows-x64` artifact was uploaded.
- GPU widescreen renderer tests workflow #4 completed successfully: archive SHA-256 verified; renderer suite passed 1,496/1,496 assertions; both GPU glue suites passed; original `runtime/vdp.c` parity passed 120 cases with zero pixel mismatches. The script runs under AddressSanitizer and UndefinedBehaviorSanitizer.
- Download the Windows build from the Actions artifact on build #702: [Windows build #702](https://github.com/TotallyJustRetro/Turrican/actions/runs/46968804227).
- Test sources are stored under `tests/gpu-widescreen-source-payload/` and expanded by `.github/workflows/gpu-widescreen-tests.yml`.
- The Windows artifact was built from commit `6c49df87e8676c852dce94491c03a84fabb27157`; later commits on this branch only add portable test sources and documentation/workflow files.
- No live gameplay validation has been done. GPU rendering remains OFF by default, and no speedup is claimed.
