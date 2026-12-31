# Dx29 Turnip Turbo reference recipe (patches/turbo/)

These patches reproduce the components listed on the reference benchmark line
for the "Dx29 Turnip Turbo v0.1.1" profile that reports 156 fps on the
DriverLab "Filling the screen" scene (vs 93.2 fps baseline, ~67% faster):

```
Dx29 Turnip Turbo v0.1.1 + ThinLTO + A6xx Loop40 + Suballoc Trim +
Cortex-A76 (No Preempt, Zero-Work Draw)
```

They are ported from the public reference repository
[github.com/dxa29only4u-ux/Dx29-Turnip](https://github.com/dxa29only4u-ux/Dx29-Turnip),
branch `turbo/a6xx-thinlto-loop40-suballoc-cortex-a76-no-preempt-zero-work-draw`,
whose `patches/series.txt` was applied in order. Each script is an
exact-anchor, idempotent source transform that fails the build if an anchor
moves (same policy as `patches/faux/faux_turbo.py`).

## Applied in this build

In the order the build runs them (after other recipe scripts, before
`patches/faux/faux_turbo.py`):

1. `a6xx_profiled_imm_autotune.py` — makes Mesa's **profiled-immediate**
   GMEM/SYSMEM autotuner the default on A6xx when no `TU_AUTOTUNE_ALGO` is
   set (A7xx+ unchanged). Explicit and drirc selections still win.
   Mapping: "Cortex-A76 (No Preempt)" + reference mode selection; `PREEMPT_OPTIMIZE`
   stays off (it is not in this recipe's series, matching "No Preempt").
2. `a6xx_small_loop40.py` — raises NIR's **aggressive** loop-unroll cap from
   32 → 40 on Adreno 6xx only (`max_unroll_iterations_aggressive`). Mapping:
   "A6xx Loop40". The normal cap stays 32.
3. `a6xx_pipeline_suballoc_trim.py` — `tu_suballoc_bo_trim()` makes unused
   GPU command-stream tail space reusable in the pipeline/shader suballocator,
   preserving the A6xx load-state reservation. Mapping: "Suballoc Trim".
4. `../a6xx_zero_work_draw_fastpath.py` — A6xx-only early `return` in all 8
   direct/multi/indirect draw entry points when zero work is guaranteed
   (`vertexCount`/`indexCount`, `instanceCount`, or `drawCount` is 0). Mapping:
   "Zero-Work Draw".
5. `patches/faux/faux_turbo.py` already provides the vertex/small-loop and
   other faux123 v1.3.1 features; its `no_vertex_preamble` covers the
   reference's "vertex uniform work" item.

The build-time flags (`TURBO_OPT_FLAGS=1` in `build_turnip.sh`, set on the
`regular` Android leg) add `-O3 -fno-plt -flto=thin -mtune=cortex-a76` via the
Meson cross file. Mapping: "ThinLTO" + "Cortex-A76".

## Source and license

Ported verbatim from the Dx29-Turnip repository (MIT, header comments
retained). The Dx29-Turnip project states these are independently maintained
experiments inspired by public Faux123 v1.3.1 release notes, not reproductions
of unpublished upstream patch code.

## Validation

- All four scripts apply cleanly (exact-anchor, idempotent) to the pristine
  Mesa base at `58359c2840f33668cfa6b007a87f7e31a9552930` and then coexist
  with `patches/faux/faux_turbo.py`.
- Runtime correctness/perf is measured on the device with DriverLab; no
  on-device claim is made here without that measurement.
