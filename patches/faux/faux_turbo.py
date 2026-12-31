#!/usr/bin/env python3
"""
turnip-faux-turbo: the turnip_faux123 v1.3.1 "turbo" driver features, ported
onto Banners-Turnip v27.0.0-20261231 (Mesa 58359c2840f33668cfa6b007a87f7e31a9552930).

Run from the Mesa source tree, after every other recipe script. Each edit
either applies or fails the build with the anchor that did not match, so a
rebased Mesa never ships as "faux-turbo" by accident.

Ported from turnip_faux123 (https://github.com/faux123/turnip-faux123-driver,
v1.3.1-turbo, binary SHA-256 c82ca60b1f4e112bde8a0f933fbcc606fe9e028b3cd45df152b480d5781600e2).
faux123's sources are private; every change below was reconstructed from the
release notes, the strings of the v1.1.x-v1.3.1 binaries and the vanilla Mesa
builds of the same commits. See patches/faux/README.md for what is faithful,
what is an approximation and what was deliberately not ported.

Summary of the edits (by faux123 release):
  v1.2.0  skip the autotuner's small-pass sysmem rule on a6xx/a7xx
          (skip_autotune_small_pass_rule, default on there, a8xx unchanged)
  v1.2.7  submit very large batches to the GPU in pieces of 256 command buffers
  v1.3.0  shader disk cache on by default; NFSMW Recompiled freeze fix for the
          Adreno 650 (indexed-draw invalidate + wait-for-me, by process name);
          TU_D3D_VERTEX_ORDER for D3D-translated titles (PC_CNTL)
  v1.3.1  vertex stages run uniform math in-shader instead of a serial
          preamble; cached-coherent memory by default on a7xx/a8xx;
          fs_wave128_when_fits / IR3_FS128; sched_tex_cap / IR3_SCHED_TEX;
          the "blob rule" (opt-in); the startup line naming this build.
Plus the faux123 knobs that needed a home: FD_DEV_FEATURES parsing for the new
props (indexed_draw_invalidate_wfm, skip_autotune_small_pass_rule,
small_kill_pass_sysmem, fs_wave128_when_fits, sched_tex_cap).
"""
import sys
from pathlib import Path


def die(msg):
    sys.exit(f"faux_turbo.py: {msg}")


def replace(path, old, new, what, count=1):
    p = Path(path)
    if not p.is_file():
        die(f"{what}: no {path} (run me from the Mesa source tree root)")
    s = p.read_text()
    n = s.count(old)
    if n == 0:
        # Not there: fine if the result of this step is already in the tree.
        # (For deletions, new == "", the "result" is simply the absence.)
        if new and new in s:
            print(f"  {what}: already applied")
            return
        die(f"{what}: anchor not found in {path} - rebase me")
    if n != count:
        die(f"{what}: anchor found {n}x (want {count}) in {path} - rebase me")
    p.write_text(s.replace(old, new, count))
    print(f"  {what}: applied")


def props_header_insert():
    """Add the new fields to struct props, keeping cube_coord_hang_quirk last
    (patches/common/apply_common.sh asserts that on the A8xx/AIO legs, where
    the WinNative series lands before this script)."""
    p = Path("src/freedreno/common/freedreno_dev_info.h")
    s = p.read_text()
    if "indexed_draw_invalidate_wfm;" in s:
        print("  dev_info.h props: already applied")
        return
    block = """
      /* turnip-faux-turbo (faux123 v1.3.1 port): extra driver props, parsed
       * from FD_DEV_FEATURES like the rest. Devices that do not set them keep
       * the C defaults (false / 0). */

      /* Emit an UCHE invalidate + wait-for-me before every indexed draw
       * (faux123 v1.3.0: NFSMW Recompiled froze on the Adreno 650). */
      bool indexed_draw_invalidate_wfm;

      /* Don't force the autotuner's sysmem default for small render passes:
       * light passes keep GMEM on a6xx/a7xx (faux123 v1.2.0). */
      bool skip_autotune_small_pass_rule;

      /* faux123 "blob rule": a pass with a single draw and no depth writes
       * renders straight to sysmem. Opt-in. */
      bool small_kill_pass_sysmem;

      /* Fragment shaders that fit the register file run at double threadsize
       * (wave128) even when not mostly fp16 (faux123 v1.3.x). */
      bool fs_wave128_when_fits;

      /* Outstanding texture fetch cap in the ir3 scheduler; 0 keeps the
       * default of 8 (faux123 "sched tex cap"). */
      uint32_t sched_tex_cap;
"""
    for anchor, where in (("      bool cube_coord_hang_quirk;", "before cube_coord_hang_quirk"),
                          ("   } props;", "at the end of struct props")):
        if anchor in s:
            if s.count(anchor) != 1:
                die(f"dev_info.h props: anchor {anchor!r} found {s.count(anchor)}x")
            p.write_text(s.replace(anchor, block + anchor, 1))
            print(f"  dev_info.h props: applied ({where})")
            return
    die("dev_info.h props: neither cube_coord_hang_quirk nor '} props;' found")


def main():
    # ---- tu_device.cc: shader disk cache on by default (faux123 v1.3.0) ----
    replace(
        "src/freedreno/vulkan/tu_device.cc",
        """      struct ir3_compiler_options ir3_options = {
         .push_ubo_with_preamble = true,
         .disable_cache = true,
""",
        """      struct ir3_compiler_options ir3_options = {
         .push_ubo_with_preamble = true,
         .disable_cache = false, /* turnip-faux-turbo (faux123 v1.3.0): shader disk cache on by default */
""",
        "disk cache default on",
    )

    # ---- tu_device.cc: no serial preamble for vertex stages (faux123 v1.3.1) ----
    replace(
        "src/freedreno/vulkan/tu_device.cc",
        """         .lower_draw_id = physical_device->info->chip >= A8XX,
      };
""",
        """         .lower_draw_id = physical_device->info->chip >= A8XX,
         /* turnip-faux-turbo (faux123 v1.3.1): vertex stages run their uniform
          * math in the shader across all threads instead of a serial
          * single-thread preamble before every draw, like the Qualcomm
          * driver. Off where shader consts load via the preamble. */
         .no_vertex_preamble =
            !physical_device->info->props.load_shader_consts_via_preamble,
      };
""",
        "no vertex preamble",
    )

    # ---- tu_device.cc: cached-coherent memory by default on a7xx/a8xx (faux123 v1.3.1) ----
    replace(
        "src/freedreno/vulkan/tu_device.cc",
        """      if (instance->drirc.misc.override_uncached_as_cache_coherent) {
          /* Retain this memory type index to override later. */
          device->preferred_uncached_as_cached_index = device->memory.type_count;
      }
""",
        """      /* turnip-faux-turbo (faux123 v1.3.1): on Adreno 7xx/8xx, buffers the
       * CPU writes prefer the cached-coherent memory type by default, like
       * faux123 (on the A722 faux123 applied it only to dedicated
       * allocations, which is not visible here). The driconf option still
       * forces it everywhere, and TU_OVERRIDE_UNCACHED_AS_CACHED=0 restores
       * the old uncached default. */
      if (instance->drirc.misc.override_uncached_as_cache_coherent ||
          (device->info->chip >= 7 && /* A7XX */
           debug_get_bool_option("TU_OVERRIDE_UNCACHED_AS_CACHED", true))) {
          /* Retain this memory type index to override later. */
          device->preferred_uncached_as_cached_index = device->memory.type_count;
      }
""",
        "cached memory default on a7xx/a8xx",
    )

    # ---- tu_device.cc: the startup line naming this build (faux123 v1.3.1) ----
    replace(
        "src/freedreno/vulkan/tu_device.cc",
        """   device->vk.pipeline_cache_import_ops = cache_import_ops;
""",
        """   device->vk.pipeline_cache_import_ops = cache_import_ops;

   /* turnip-faux-turbo: the faux123-style startup line, so a log shows which
    * build loaded (faux123 v1.3.1 prints the same fields for turnip_faux123). */
   mesa_logi("turnip-faux-turbo v1.3.1 (Banners v27.0.0-20261231) on %s: "
             "tp_ubwc_flag_hint=%d skip_small_pass_rule=%d blob_rule=%d "
             "fs_wave128=%d sched_tex_cap=%u d3d_vertex_order=%d disk_cache=1",
             device->name, device->info->props.enable_tp_ubwc_flag_hint,
             device->info->props.skip_autotune_small_pass_rule,
             device->info->props.small_kill_pass_sysmem,
             device->info->props.fs_wave128_when_fits,
             device->info->props.sched_tex_cap,
             tu_faux_d3d_vertex_order());
""",
        "startup line",
    )

    # ---- tu_cmd_buffer.h: the two process heuristics, shared with the log ----
    replace(
        "src/freedreno/vulkan/tu_cmd_buffer.h",
        """template <chip CHIP>
void
tu_emit_event_write(struct tu_cmd_buffer *cmd,
                    struct tu_cs *cs,
                    enum fd_gpu_event event);
""",
        """template <chip CHIP>
void
tu_emit_event_write(struct tu_cmd_buffer *cmd,
                    struct tu_cs *cs,
                    enum fd_gpu_event event);

/* turnip-faux-turbo (faux123 v1.3.1 port): process-based heuristics, shared by
 * the draw path here and the startup line in tu_device.cc. */
bool tu_faux_d3d_vertex_order(void);
bool tu_faux_a650_indexed_wa(const struct fd_dev_info *info,
                             const struct fd_dev_id *id);
""",
        "process heuristics decl",
    )

    # ---- tu_cmd_buffer.cc: includes for the heuristics ----
    replace(
        "src/freedreno/vulkan/tu_cmd_buffer.cc",
        """#include "tu_trace_bin_layout.h"
""",
        """#include "tu_trace_bin_layout.h"

/* turnip-faux-turbo */
#include <ctype.h>
#include "util/u_debug.h"
#include "util/u_process.h"
""",
        "cmd buffer includes",
    )

    # ---- tu_cmd_buffer.cc: heuristic implementations ----
    replace(
        "src/freedreno/vulkan/tu_cmd_buffer.cc",
        """template <chip CHIP>
static VkResult
tu6_draw_common(struct tu_cmd_buffer *cmd,
                struct tu_cs *cs,
                bool indexed,
                /* note: draw_count is 0 for indirect */
                uint32_t draw_count)
{
""",
        """/* turnip-faux-turbo (faux123 v1.3.1 port) ------------------------------- */

static bool
tu_faux_proc_is(const char *prefix)
{
   const char *proc = util_get_process_name();
   if (!proc)
      return false;

   for (unsigned i = 0; prefix[i]; i++) {
      if (tolower((unsigned char)proc[i]) != tolower((unsigned char)prefix[i]))
         return false;
   }
   return true;
}

bool
tu_faux_d3d_vertex_order(void)
{
   /* NFSMW Recompiled: the Android package is io.github.nfsmwrecomp (the
    * kernel may truncate the process name to 15 characters, so the prefix
    * stops at "io.github.nfsm"); on the desktop builds it is the windowed
    * "NFSMW Recompiled". TU_D3D_VERTEX_ORDER=1|0 overrides. */
   static bool enable;
   static bool enable_loaded = false;
   if (!enable_loaded) {
      bool auto_enable = tu_faux_proc_is("io.github.nfsm") ||
                         tu_faux_proc_is("NFSMW Recompiled");
      enable = debug_get_bool_option("TU_D3D_VERTEX_ORDER", auto_enable);
      enable_loaded = true;
   }
   return enable;
}

bool
tu_faux_a650_indexed_wa(const struct fd_dev_info *info,
                        const struct fd_dev_id *id)
{
   static bool enable;
   static bool enable_loaded = false;
   if (!enable_loaded) {
      bool auto_enable = tu_faux_proc_is("io.github.nfsm") ||
                         tu_faux_proc_is("NFSMW Recompiled");
      enable = debug_get_bool_option("TU_A650IDX", auto_enable);
      enable_loaded = true;
   }

   /* FD_DEV_FEATURES=indexed_draw_invalidate_wfm=true forces it everywhere;
    * auto-detection only applies on the Adreno 650 (faux123 v1.3.0: NFSMW
    * Recompiled froze during races there). */
   if (info->props.indexed_draw_invalidate_wfm)
      return true;
   if (!enable)
      return false;
   return fd_dev_gpu_id(id) == 650;
}

template <chip CHIP>
static VkResult
tu6_draw_common(struct tu_cmd_buffer *cmd,
                struct tu_cs *cs,
                bool indexed,
                /* note: draw_count is 0 for indirect */
                uint32_t draw_count)
{
""",
        "process heuristics",
    )

    # ---- tu_cmd_buffer.cc: the A650 indexed-draw invalidate + WFM ----
    replace(
        "src/freedreno/vulkan/tu_cmd_buffer.cc",
        """      const_cast<char *>(program->stage_blake3[MESA_SHADER_FRAGMENT]));

   /* Emit state first, because it's needed for bandwidth calculations */
""",
        """      const_cast<char *>(program->stage_blake3[MESA_SHADER_FRAGMENT]));

   /* turnip-faux-turbo (faux123 v1.3.0): NFSMW Recompiled on the Adreno 650
    * froze during races; invalidate the caches the CP reads indices through
    * and wait for it before each indexed draw. */
   if (indexed &&
       tu_faux_a650_indexed_wa(cmd->device->physical_device->info,
                               &cmd->device->physical_device->dev_id)) {
      tu_emit_event_write<CHIP>(cmd, cs, FD_CACHE_INVALIDATE);
      tu_cs_emit_pkt7(cs, CP_WAIT_FOR_ME, 0);
   }

   /* Emit state first, because it's needed for bandwidth calculations */
""",
        "A650 indexed-draw invalidate+wfm",
    )

    # ---- tu_cmd_buffer.cc: TU_D3D_VERTEX_ORDER at PC_CNTL ----
    replace(
        "src/freedreno/vulkan/tu_cmd_buffer.cc",
        """      bool primitive_restart = primitive_restart_enabled && indexed;
      bool provoking_vtx_last =
         cmd->vk.dynamic_graphics_state.rs.provoking_vertex ==
         VK_PROVOKING_VERTEX_MODE_LAST_VERTEX_EXT;
""",
        """      bool primitive_restart = primitive_restart_enabled && indexed;
      bool provoking_vtx_last =
         cmd->vk.dynamic_graphics_state.rs.provoking_vertex ==
         VK_PROVOKING_VERTEX_MODE_LAST_VERTEX_EXT;

      /* turnip-faux-turbo (faux123 v1.3.x): TU_D3D_VERTEX_ORDER forces
       * first-vertex provoking semantics for D3D-translated titles. */
      if (tu_faux_d3d_vertex_order())
         provoking_vtx_last = false;
""",
        "TU_D3D_VERTEX_ORDER",
    )

    # ---- tu_autotune.cc: small passes keep GMEM on a6xx/a7xx (faux123 v1.2.0) ----
    replace(
        "src/freedreno/vulkan/tu_autotune.cc",
        """   bool ignore_small_rp = !config.test(mod_flag::TUNE_SMALL) && rp_state->drawcall_count < 5 &&
                          (!latency_info || !latency_info->seen_latency_spike);
""",
        """   bool ignore_small_rp = !config.test(mod_flag::TUNE_SMALL) && rp_state->drawcall_count < 5 &&
                          (!latency_info || !latency_info->seen_latency_spike) &&
                          /* turnip-faux-turbo (faux123 v1.2.0): light passes with few
                           * draws keep using GMEM on a6xx/a7xx instead of the sysmem
                           * default; a8xx keeps the old behavior. */
                          !cmd_buffer->device->physical_device->info->props.skip_autotune_small_pass_rule;
""",
        "skip small-pass sysmem rule",
    )

    # ---- tu_autotune.cc: the blob rule (faux123 v1.3.x, opt-in) ----
    replace(
        "src/freedreno/vulkan/tu_autotune.cc",
        """   if (ignore_small_rp)
      return forced("Too few draws to tune", default_mode);
""",
        """   if (ignore_small_rp)
      return forced("Too few draws to tune", default_mode);

   /* turnip-faux-turbo (faux123 v1.3.x "blob rule"): like the Qualcomm driver,
    * a pass with a single draw and no depth writes renders straight to sysmem.
    * Opt-in: FD_DEV_FEATURES=small_kill_pass_sysmem=true. */
   if (cmd_buffer->device->physical_device->info->props.small_kill_pass_sysmem &&
       rp_state->drawcall_count == 1 &&
       !cmd_buffer->vk.dynamic_graphics_state.ds.depth.write_enable)
      return forced("faux blob rule: 1 draw, no depth writes", render_mode::SYSMEM);
""",
        "blob rule",
    )

    # ---- ir3_compiler.h: the new compiler option ----
    replace(
        "src/freedreno/ir3/ir3_compiler.h",
        """   /* If draw_id should be lowered in nir */
   bool lower_draw_id;
};
""",
        """   /* If draw_id should be lowered in nir */
   bool lower_draw_id;

   /* turnip-faux-turbo (faux123 v1.3.1): skip the preamble for vertex stages;
    * their uniform math runs in the shader across all threads, like the
    * Qualcomm driver. */
   bool no_vertex_preamble;
};
""",
        "no_vertex_preamble option",
    )

    # ---- ir3_nir.c: no serial preamble for vertex stages (faux123 v1.3.1) ----
    replace(
        "src/freedreno/ir3/ir3_nir.c",
        """   if (so->compiler->has_preamble &&
       !(ir3_shader_debug & IR3_DBG_NOPREAMBLE))
      progress |= OPT(s, ir3_nir_opt_preamble, so);
""",
        """   if (so->compiler->has_preamble &&
       !(ir3_shader_debug & IR3_DBG_NOPREAMBLE) &&
       /* turnip-faux-turbo (faux123 v1.3.1): vertex stages no longer run their
        * uniform math as a serial single-thread preamble before every draw;
        * like the Qualcomm driver it runs in the shader across all threads.
        * FS/CS keep their preambles. */
       !(so->compiler->options.no_vertex_preamble &&
         so->type < MESA_SHADER_FRAGMENT))
      progress |= OPT(s, ir3_nir_opt_preamble, so);
""",
        "no vertex preamble",
    )

    # ---- ir3.c: include for the option reads ----
    replace(
        "src/freedreno/ir3/ir3.c",
        """#include "util/u_math.h"

#include "instr-a3xx.h"
""",
        """#include "util/u_math.h"
#include "util/u_debug.h"

#include "instr-a3xx.h"
""",
        "ir3.c include",
    )

    # ---- ir3.c: IR3_FS128 helper (faux123 v1.3.x) ----
    replace(
        "src/freedreno/ir3/ir3.c",
        """ * Thus, the performance impact of doubling threadsize is quite complicated, and
 * we use heuristics when the choice is available to us.
 */
bool
ir3_should_double_threadsize(struct ir3_shader_variant *v, unsigned regs_count)
""",
        """ * Thus, the performance impact of doubling threadsize is quite complicated, and
 * we use heuristics when the choice is available to us.
 */
static bool
ir3_faux_fs128(void)
{
   /* turnip-faux-turbo (faux123 v1.3.x): IR3_FS128 forces fragment shaders
    * that fit the register file to double threadsize. */
   static bool enable;
   static bool enable_loaded = false;
   if (!enable_loaded) {
      enable = debug_get_bool_option("IR3_FS128", false);
      enable_loaded = true;
   }
   return enable;
}

bool
ir3_should_double_threadsize(struct ir3_shader_variant *v, unsigned regs_count)
""",
        "IR3_FS128 helper",
    )

    # ---- ir3.c: fs_wave128_when_fits ----
    replace(
        "src/freedreno/ir3/ir3.c",
        """      if (!v->ir || uses_significant_16bit_alu(v)) {
         /* Check that doubling the threadsize wouldn't exceed the regfile size */
         return regs_count * 2 <= compiler->reg_size_vec4;
      } else {
         return regs_count * 2 <= compiler->reg_size_vec4 / 4;
      }
""",
        """      if (!v->ir || uses_significant_16bit_alu(v)) {
         /* Check that doubling the threadsize wouldn't exceed the regfile size */
         return regs_count * 2 <= compiler->reg_size_vec4;
      } else if ((compiler->info->props.fs_wave128_when_fits || ir3_faux_fs128()) &&
                 v->type == MESA_SHADER_FRAGMENT) {
         /* turnip-faux-turbo (faux123 v1.3.x "fs_wave128_when_fits"): a
          * fragment shader that fits the register file runs at double
          * threadsize even when it is not mostly fp16. */
         return regs_count * 2 <= compiler->reg_size_vec4;
      } else {
         return regs_count * 2 <= compiler->reg_size_vec4 / 4;
      }
""",
        "fs_wave128_when_fits",
    )

    # ---- ir3_sched.c: include + per-compile texture cap ----
    replace(
        "src/freedreno/ir3/ir3_sched.c",
        """#include "util/dag.h"
#include "util/u_math.h"
""",
        """#include "util/dag.h"
#include "util/u_math.h"
#include "util/u_debug.h"
""",
        "ir3_sched.c include",
    )
    replace(
        "src/freedreno/ir3/ir3_sched.c",
        """   int remaining_kills;
   int remaining_tex;
""",
        """   int remaining_kills;
   int remaining_tex;

   /* turnip-faux-turbo (faux123 "sched tex cap"): outstanding texture fetch
    * limit for should_defer, resolved once per compile from IR3_SCHED_TEX or
    * the device props; 0 keeps the default of 8. */
   unsigned faux_tex_cap;
""",
        "sched ctx tex cap",
    )
    replace(
        "src/freedreno/ir3/ir3_sched.c",
        """   ctx->ir = ir;
   ctx->compiler = ir->compiler;
""",
        """   ctx->ir = ir;
   ctx->compiler = ir->compiler;

   /* turnip-faux-turbo: resolve the scheduler's outstanding texture cap. */
   ctx->faux_tex_cap = debug_get_num_option(
      "IR3_SCHED_TEX", ir->compiler->info->props.sched_tex_cap);
""",
        "sched tex cap init",
    )
    replace(
        "src/freedreno/ir3/ir3_sched.c",
        """   if (ctx->sy_index - ctx->first_outstanding_sy_index >= 8 && is_sy_producer(instr))
      return true;
""",
        """   if (ctx->sy_index - ctx->first_outstanding_sy_index >=
          (ctx->faux_tex_cap ? ctx->faux_tex_cap : 8) &&
       is_sy_producer(instr))
      return true;
""",
        "sched tex cap",
    )

    # ---- freedreno_dev_info.h: the new props ----
    props_header_insert()

    # ---- freedreno_dev_info.py: FD_DEV_FEATURES parsing for the new props ----
    replace(
        "src/freedreno/common/freedreno_dev_info.py",
        """            GPUProps.unique_props[(name, structname)] = val

template = \"\"\"\\
""",
        """            GPUProps.unique_props[(name, structname)] = val

# turnip-faux-turbo (faux123 v1.3.1 port): extra driver props, parsed from
# FD_DEV_FEATURES like the rest. Devices that do not set them keep the C
# defaults (false / 0).
GPUProps.unique_props.update({
    ("indexed_draw_invalidate_wfm", "props"): False,
    ("skip_autotune_small_pass_rule", "props"): False,
    ("small_kill_pass_sysmem", "props"): False,
    ("fs_wave128_when_fits", "props"): False,
    ("sched_tex_cap", "props"): 0,
})

template = \"\"\"\\
""",
        "FD_DEV_FEATURES parsing",
    )

    # ---- freedreno_dev_info.py: the v1.2.0 default for a6xx/a7xx ----
    replace(
        "src/freedreno/common/freedreno_dev_info.py",
        """        self.props = Struct()
        self.quirks = Struct()
""",
        """        self.props = Struct()
        self.quirks = Struct()

        # turnip-faux-turbo (faux123 v1.2.0): small render passes with few
        # draws no longer fall back to the autotuner's sysmem default on
        # a6xx/a7xx; light passes keep rendering through GMEM there, a8xx
        # keeps the old behavior. FD_DEV_FEATURES overrides it at run time.
        self.props.skip_autotune_small_pass_rule = 6 <= chip.value <= 7
""",
        "skip small-pass rule default",
    )

    # ---- tu_queue.cc: submit in pieces of 256 command buffers (faux123 v1.2.7) ----
    replace(
        "src/freedreno/vulkan/tu_queue.cc",
        """   void *submit = tu_submit_create(device);
   if (!submit)
      goto fail_create_submit;

   result = resolve_vis_stream_patchpoints(queue, submit, &dump_cmds,
                                           cmd_buffers, cmdbuf_count);
   if (result != VK_SUCCESS)
      goto out;

   result = resolve_cb_control_patchpoints(queue, submit, &dump_cmds,
                                           cmd_buffers, cmdbuf_count);

   if (result != VK_SUCCESS)
      goto out;

   if (has_trace_points) {
      tu_u_trace_submission_data_create(
         device, cmd_buffers, cmdbuf_count, &u_trace_submission_data);
   }

   for (uint32_t i = 0; i < cmdbuf_count; i++) {
""",
        """   if (has_trace_points) {
      tu_u_trace_submission_data_create(
         device, cmd_buffers, cmdbuf_count, &u_trace_submission_data);
   }

   /* turnip-faux-turbo (faux123 v1.2.7): a single submit with thousands of
    * command buffers made the kernel report the GPU lost or hang the driver.
    * Send such a batch to the GPU in pieces of 256 command buffers: the
    * waits ride the first piece, the signals and the trace data the last,
    * and the pieces run in order on the queue. Batches of 256 or fewer go
    * out exactly as before. */
   const uint32_t faux_chunk = 256;
   uint32_t chunk_count = (cmdbuf_count + faux_chunk - 1) / faux_chunk;
   if (chunk_count == 0)
      chunk_count = 1;
   if (FD_RD_DUMP(ENABLE))
      chunk_count = 1; /* the RD dump below captures the whole submission */

   for (uint32_t chunk = 0; chunk < chunk_count; chunk++) {
      void *submit = tu_submit_create(device);
      if (!submit) {
         result = VK_ERROR_OUT_OF_HOST_MEMORY;
         mtx_unlock(&device->submit_mutex);
         goto out;
      }

      uint32_t first = chunk * faux_chunk;
      uint32_t count = cmdbuf_count - first;
      if (count > faux_chunk)
         count = faux_chunk;

      result = resolve_vis_stream_patchpoints(queue, submit, &dump_cmds,
                                              cmd_buffers + first, count);
      if (result != VK_SUCCESS) {
         tu_submit_finish(device, submit);
         mtx_unlock(&device->submit_mutex);
         goto out;
      }

      result = resolve_cb_control_patchpoints(queue, submit, &dump_cmds,
                                              cmd_buffers + first, count);
      if (result != VK_SUCCESS) {
         tu_submit_finish(device, submit);
         mtx_unlock(&device->submit_mutex);
         goto out;
      }

      for (uint32_t i = first; i < first + count; i++) {
""",
        "submit chunking: loop head",
    )
    replace(
        "src/freedreno/vulkan/tu_queue.cc",
        """   autotune_cs = device->autotune->on_submit(cmd_buffers, cmdbuf_count);
   if (autotune_cs) {
      submit_add_entries(device, submit, &dump_cmds, autotune_cs->entries,
                         autotune_cs->entry_count);
   }
""",
        """      if (chunk + 1 == chunk_count) {
         autotune_cs = device->autotune->on_submit(cmd_buffers + first, count);
         if (autotune_cs) {
            submit_add_entries(device, submit, &dump_cmds, autotune_cs->entries,
                               autotune_cs->entry_count);
         }
      }

      /* turnip-faux-turbo: waits ride the first chunk, signals and the trace
       * data the last; the chunks execute in order on the queue. */
      result =
         tu_queue_submit(queue, submit,
                         chunk == 0 ? vk_submit->waits : NULL,
                         chunk == 0 ? vk_submit->wait_count : 0u,
                         chunk + 1 == chunk_count ? vk_submit->signals : NULL,
                         chunk + 1 == chunk_count ? vk_submit->signal_count : 0u,
                         chunk + 1 == chunk_count ? u_trace_submission_data : NULL);
      tu_submit_finish(device, submit);
      if (result != VK_SUCCESS) {
         mtx_unlock(&device->submit_mutex);
         goto out;
      }
   }
""",
        "submit chunking: per-chunk submit",
    )
    replace(
        "src/freedreno/vulkan/tu_queue.cc",
        """   result =
      tu_queue_submit(queue, submit, vk_submit->waits, vk_submit->wait_count,
                      vk_submit->signals, vk_submit->signal_count,
                      u_trace_submission_data);

   if (result != VK_SUCCESS) {
      mtx_unlock(&device->submit_mutex);
      goto out;
   }

""",
        "",
        "submit chunking: old single submit removed",
    )
    replace(
        "src/freedreno/vulkan/tu_queue.cc",
        """out:
   tu_submit_finish(device, submit);

fail_create_submit:
""",
        """out:
""",
        "submit chunking: tail",
    )

    print("faux_turbo.py: done - turnip-faux-turbo v1.3.1 features applied")


main()
