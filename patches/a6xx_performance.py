#!/usr/bin/env python3
"""A6xx draw-call fast exits for the Mesa Turnip driver.

This patch intentionally limits itself to CPU-recorded zero-work draws.  It does
not guess indirect draw counts, change GMEM selection, or alter cache/lifetime
rules.  The remaining draw hot path is still Mesa's own state machinery.
"""
import sys
from pathlib import Path


def die(msg):
    sys.exit(f"a6xx_performance.py: {msg}")


def replace(path, old, new, what, count=1):
    p = Path(path)
    s = p.read_text()
    n = s.count(old)
    if n == 0:
        if new and new in s:
            print(f"  {what}: already applied")
            return
        die(f"{what}: anchor not found in {path}")
    if n != count:
        die(f"{what}: anchor found {n}x (want {count})")
    p.write_text(s.replace(old, new, count))
    print(f"  {what}: applied")


replace(
    "src/freedreno/vulkan/tu_cmd_buffer.cc",
    """   VK_FROM_HANDLE(tu_cmd_buffer, cmd, commandBuffer);
   struct tu_cs *cs = &cmd->draw_cs;

   tu6_emit_vs_params<CHIP>(cmd, NULL, 0, firstVertex, firstInstance);
""",
    """   VK_FROM_HANDLE(tu_cmd_buffer, cmd, commandBuffer);

   /* A6xx: CP_DRAW_INDX_OFFSET with no vertices performs no raster work but
    * can still traverse the full draw-state machinery.  Vulkan permits
    * vertexCount == 0.  Instance count is irrelevant when vertex count is
    * zero, and no recording-time state or GPU synchronization is altered. */
   if constexpr (CHIP == A6XX) {
      if (vertexCount == 0)
         return;
   }

   struct tu_cs *cs = &cmd->draw_cs;
   tu6_emit_vs_params<CHIP>(cmd, NULL, 0, firstVertex, firstInstance);
""",
    "A6xx zero-vertex Draw fast exit",
)

replace(
    "src/freedreno/vulkan/tu_cmd_buffer.cc",
    """   VK_FROM_HANDLE(tu_cmd_buffer, cmd, commandBuffer);
   struct tu_cs *cs = &cmd->draw_cs;

   tu6_emit_vs_params<CHIP>(cmd, NULL, 0, vertexOffset, firstInstance);
""",
    """   VK_FROM_HANDLE(tu_cmd_buffer, cmd, commandBuffer);

   /* A6xx: avoid recording a draw packet and traversing draw-state emission
    * for a known-zero indexed draw.  Vulkan permits indexCount == 0. */
   if constexpr (CHIP == A6XX) {
      if (indexCount == 0)
         return;
   }

   struct tu_cs *cs = &cmd->draw_cs;
   tu6_emit_vs_params<CHIP>(cmd, NULL, 0, vertexOffset, firstInstance);
""",
    "A6xx zero-index DrawIndexed fast exit",
)

# Multi-draw entries already call the common draw machinery for each draw.
# Their count-less entries return when drawCount is zero, and all per-item
# indexCount/vertexCount packets remain intact.  Do not add an indirect-count
# optimization: indirect data is resolved asynchronously by the GPU and must
# retain Mesa's existing synchronization and patchpoint behavior.
print("a6xx_performance.py: complete")
