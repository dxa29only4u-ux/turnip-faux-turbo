# turnip-faux-turbo port (patches/faux/README.md)

This directory carries the reverse-engineered port of the private
[turnip_faux123](https://github.com/faux123/turnip-faux123-driver) driver,
v1.3.1-turbo (binary SHA-256
`c82ca60b1f4e112bde8a0f933fbcc606fe9e028b3cd45df152b480d5781600e2`),
onto Banners-Turnip v27.0.0-20261231 (Mesa commit
`58359c2840f33668cfa6b007a87f7e31a9552930`).

faux123's sources are private, so every change below was reconstructed from
the release notes, the strings of the v1.1.x-v1.3.1 binaries and the
vanilla Mesa builds of the same commits. Fidelity is documented per feature
below; anything not listed is either not ported or ported as an approximation.

## How the port is applied

- The only file that applies these edits is
  [`faux_turbo.py`](faux_turbo.py), a Python script run from the Mesa source
  tree root, after every other recipe step (apply_common.sh, the
  `EXTRA_PATCH` patches and the other `EXTRA_SCRIPT` Python scripts).
- Every edit is an exact-anchor replacement guarded by a count check: if the
  anchor is missing or ambiguous, the script dies and the build fails.
  A rebase of Mesa therefore fails loudly instead of shipping a
  half-ported driver.
- `patches/faux/README.md` is documentation only; the build never reads it.

## Ported features (by faux123 release)

### v1.2.0 — skip the autotuner's small-pass sysmem rule on a6xx/a7xx

- New driver props `skip_autotune_small_pass_rule` (plus
  `indexed_draw_invalidate_wfm`, `small_kill_pass_sysmem`,
  `fs_wave128_when_fits`, `sched_tex_cap`) are added to the `props` struct
  in `src/freedreno/common/freedreno_dev_info.h` and parsed from
  `FD_DEV_FEATURES` (see `src/freedreno/common/freedreno_dev_info.py`).
  Devices that do not set them keep the C defaults (false / 0).
- `skip_autotune_small_pass_rule` defaults to **true** for the a6xx/a7xx
  device tables (a8xx keeps the old behavior). When set, a render pass
  with few draws is no longer forced to the autotuner's sysmem default on
  a6xx/a7xx; light passes keep using GMEM there. The same prop is read by
  `tu_autotune.cc` (`ignore_small_rp`).

### v1.2.7 — submit very large batches in pieces of 256 command buffers

`tu_queue_submit()` now sends a batch of command buffers to the GPU in
pieces of at most 256 command buffers:

- each piece gets its own submit (`tu_submit_create`/`tu_submit_finish`);
- the visibility-stream and command-buffer-control patchpoint resolution
  runs per piece over that piece's buffer range;
- the waits ride the first piece, the signals and the trace submission
  data ride the last piece; the pieces are submitted in order;
- batches of 256 or fewer go out exactly as before. With RD dumps
  enabled the whole submission stays in one piece (the RD dump below
  captures the whole submission).

### v1.3.0 — shader disk cache on by default

`ir3_options.disable_cache` is set to `false` (it was `true`), so shaders
compile once and are reused on the next launch.

### v1.3.0 — NFSMW Recompiled freeze fix on the Adreno 650

When the driver runs under the NFSMW Recompiled process (process-name
detection, prefix-tolerant to the kernel's 15-character truncation, or
the `TU_A650IDX=1` override), every indexed draw on the Adreno 650 (chip
id 650) emits a `FD_CACHE_INVALIDATE` event and a `CP_WAIT_FOR_ME`
before the draw. Setting the prop `indexed_draw_invalidate_wfm=true`
forces the same for every Adreno.

### v1.3.0/v1.3.x — TU_D3D_VERTEX_ORDER

- Auto-enabled when running under the NFSMW Recompiled process (same
  detection as above); the `TU_D3D_VERTEX_ORDER=1|0` debug option
  overrides.
- When enabled, the provoking-vertex mode is forced to
  first-vertex provoking semantics at `PC_CNTL` (the provoking-vertex
  mode from the dynamic state is ignored).

### v1.3.1 — vertex stages no longer run uniform math as a serial preamble

- New compiler option `no_vertex_preamble` in
  `src/freedreno/ir3/ir3_compiler.h`; set in `tu_device.cc` to
  `!props.load_shader_consts_via_preamble` (off where shader consts
  load via the preamble, e.g. a7xx_gen3).
- In `src/freedreno/ir3/ir3_nir.c`, the per-stage `ir3_opt_preamble`
  pass is skipped for stages below `MESA_SHADER_FRAGMENT` (vertex and
  geometry) when the option is on; fragment and compute stages keep
  their preambles.

### v1.3.1 — cached-coherent memory by default on a7xx/a8xx

Buffers the CPU writes prefer the cached-coherent memory type by
default on a7xx/a8xx (the `override_uncached_as_cache_coherent`
driconf option still forces it everywhere, and
`TU_OVERRIDE_UNCACHED_AS_CACHED=0` restores the old uncached default).

### v1.3.1 — `fs_wave128_when_fits` / IR3_FS128

- Prop `fs_wave128_when_fits`: a fragment shader that fits the register
  file may double its threadsize even when it is not mostly fp16.
- Debug option `IR3_FS128` (default off) has the same effect.
- Implemented in `ir3_should_double_threadsize()` (`src/freedreno/ir3/ir3.c`).

### v1.3.1 — sched_tex_cap / IR3_SCHED_TEX

- Prop `sched_tex_cap` (default 0 = keep the default of 8) and debug
  option `IR3_SCHED_TEX` (int64) set the scheduler's outstanding
  texture fetch cap used by `ir3_sched_should_defer()`.
- Implemented in `src/freedreno/ir3/ir3_sched.c`.

### v1.3.1 — the blob rule (opt-in)

When the prop `small_kill_pass_sysmem=true`, a pass with a single draw
and no depth writes renders straight to sysmem (a forced
`SYSMEM` render mode, like the Qualcomm driver). Opt-in only.

### v1.3.1 — startup line

The driver logs a line naming this build, e.g.:

    turnip-faux-turbo v1.3.1 (Banners v27.0.0-20261231) on <dev>: tp_ubwc_flag_hint=... skip_small_pass_rule=... blob_rule=... fs_wave128=... sched_tex_cap=... d3d_vertex_order=... disk_cache=1

Environment knobs (debug options):

- `TU_D3D_VERTEX_ORDER` (default: auto-enable under the NFSMW Recompiled process)
- `TU_A650IDX` (default: auto-enable under the NFSMW Recompiled process, then restricted to the Adreno 650)
- `IR3_FS128` (default off)
- `IR3_SCHED_TEX` (overrides the `sched_tex_cap` prop)
- `TU_OVERRIDE_UNCACHED_AS_CACHED` (default: the cached-coherent default on a7xx/a8xx)

## A6xx performance optimization (zero-work draws)

- `patches/a6xx_performance.py` is applied to the regular, 710/720-test,
  and 8G2-OneUI A6xx recipes. It is not applied to the mixed AIO recipe because
  the AIO/A8xx patches alter the direct-draw entrypoint layout.
- It only removes CPU-recorded `VkDraw(vertexCount == 0)` and
  `VkDrawIndexed(indexCount == 0)` work on compiled A6xx draw entrypoints.
- It does not guess indirect draw counts, force GMEM/SYSMEM, or modify cache,
  synchronization, or resource-lifetime behavior.
- The optimization is unmeasured on hardware; no FPS gain is claimed until
  DriverLab or equivalent on-device benchmarks are run.

## Not ported (documented divergence)

These faux123 changes are deliberately not ported; Banners-Turnip keeps
its own behavior for them:

- The A722 faux flip heuristics (Banners keeps A722 `disable_gmem`
  because of CCU faults).
- v1.2.8 fast clears.
- The binning threshold.
- The deep IR3 rewrites (LICM, MAD16, trig and loop optimizations).
- The `TU_SAMPLESPCT` / `TU_MINVERTS` autotune rules.
- The MGS4 strings and the a722debug logs.

## Source of the reconstruction

- Release notes: `faux-release-notes.txt` (v1.0.0 - v1.3.1).
- Strings in the v1.1.x-v1.3.1 binaries (startup line, debug option
  names, FD_DEV_FEATURES feature names).
- Vanilla Mesa source of the same commits (anchors and call sites).
- The v1.3.1 binary SHA-256 above, for identification.
