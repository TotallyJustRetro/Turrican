# GPU widescreen test-source payload

The eight adjacent `part-NN.b64` files concatenate to a gzip-compressed tar archive. The CI workflow decodes the archive, verifies its SHA-256, extracts the original test sources and the original software VDP reference, then runs `tests/run_core_tests.sh`.

The package intentionally excludes the optional atlas runtime and its known failing P2-only generation-selection regression. The Windows installer payload is stored separately under `build-overrides/gpu-widescreen-payload/`.
