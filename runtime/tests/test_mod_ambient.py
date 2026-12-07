#!/usr/bin/env python3
"""Guard ambient margins as a mod-owned, presentation-only OpenGL feature."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MAIN = (ROOT / "runtime/src/main.cpp").read_text(encoding="utf-8")
HEADER = (ROOT / "runtime/include/mod_plugins.h").read_text(encoding="utf-8")
GL = (ROOT / "runtime/src/gpu_gl_renderer.c").read_text(encoding="utf-8")
PGPU = (ROOT / "runtime/src/presentation_gpu.inc").read_text(encoding="utf-8")
CMAKE = (ROOT / "runtime/runtime.cmake").read_text(encoding="utf-8")
BUILTIN = (ROOT / "runtime/src/mod_builtin_ambient.c").read_text(encoding="utf-8")
MANIFEST = (
    ROOT / "mods/builtin/packages/psx.presentation.ambient/1.0.0/manifest.toml"
).read_text(encoding="utf-8")

# Mod-owned: no [video] key, set only by an activation plugin, off by default.
assert "psx_mod_set_ambient_margins" in HEADER
assert "g_ambient_margins = 0;" in MAIN, "a new session starts with ambient off"
assert "gl_renderer_set_ambient_margins(g_ambient_margins)" in MAIN
assert 'psx_mod_register_activation_plugin("psx.ambient"' in BUILTIN
assert "mod_builtin_ambient.c" in CMAKE
assert 'id = "psx.presentation.ambient"' in MANIFEST
assert "default_enabled = false" in MANIFEST
assert 'id = "psx.ambient"' in MANIFEST

# Every letterboxing present path goes through present_margins, and bezel
# art keeps precedence over the fill.
assert GL.count("present_margins(ww, wh, lx, ly, lw, lh,") == 3, \
    "CPU/24-bit, HD-movie and VRAM present paths fill their margins"
assert "present_margins(ww, wh, lx, ly, lw, lh, s_pgpu_color," in PGPU
# The definition, not the forward declaration near the top of the file.
margins = GL[GL.rindex("static void present_margins(int ww, int wh, int lx"):]
margins = margins[: margins.index("\n}\n")]
assert margins.index("s_bezel_tex") < margins.index("s_ambient_level"), \
    "bezel art wins over the ambient fill"
assert "if (s_ambient_level > 0)" in margins, "off costs nothing"
# The context owns the names; shutdown must forget them.
assert "ambient_release();" in GL

print("mod-owned ambient margins guard passed")
