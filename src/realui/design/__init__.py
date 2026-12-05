from __future__ import annotations

from typing import Any

from realui.design.fonts import (
    BUNDLED_FONTS,
    STATIC_FONTS_DIR,
    SYSTEM_FONTS,
    VALID_FONT_NAMES,
    build_font_css,
    is_valid_font_spec,
)
from realui.design.icons import VALID_ICONS, render_icon_svg
from realui.design.presets import BASE_CSS, MATERIAL_CSS, VALID_PRESETS, LINEAR_CSS
from realui.design.tokens import (
    DENSITY_TOKENS,
    RADIUS_SCALE,
    SHADOW_SCALE,
    SPACING_SCALE,
    STYLE_KEYS,
    THEME_KEYS,
    THEME_MODES,
    VALID_DENSITIES,
)

# Variables du thème sombre réutilisées en mode dark forcé et en mode auto OS
DARK_MODE_VARS = """
  --rui-bg: #0f172a;
  --rui-surface: #1e293b;
  --rui-text: #f8fafc;
  --rui-muted: #94a3b8;
  --rui-border: #334155;
  --rui-danger: #f87171;
"""


def resolve_theme_meta(theme: dict[str, Any]) -> dict[str, str]:
    """Extrait les métadonnées actives du thème (preset, mode, densité)."""
    preset = str(theme.get("preset", "real"))
    if preset not in VALID_PRESETS:
        preset = "real"
    mode = str(theme.get("mode", "auto"))
    if mode not in THEME_MODES:
        mode = "auto"
    density = str(theme.get("density", "comfortable"))
    if density not in VALID_DENSITIES:
        density = "comfortable"
    return {"preset": preset, "mode": mode, "density": density}


def _compile_style_rule(name: str, rules: dict[str, Any]) -> str:
    """Compile un bloc `style <nom> {}` en classe CSS réutilisable (.rui-style-<nom>)."""
    declarations: list[str] = []
    for key, val in rules.items():
        if key == "padding":
            declarations.append(f"padding: {SPACING_SCALE.get(str(val), str(val))};")
        elif key == "gap" and isinstance(val, int):
            declarations.append(f"gap: {val * 0.25}rem;")
        elif key == "background":
            bg = "var(--rui-surface)" if val == "surface" else str(val)
            declarations.append(f"background: {bg};")
        elif key == "border" and val is True:
            declarations.append("border: 1px solid var(--rui-border);")
        elif key == "shadow":
            declarations.append(f"box-shadow: {SHADOW_SCALE.get(str(val), str(val))};")
        elif key == "rounded":
            declarations.append(f"border-radius: {RADIUS_SCALE.get(str(val), str(val))};")
        elif key in ("color", "width", "max-width"):
            declarations.append(f"{key}: {val};")
    return f".rui-style-{name} {{ {' '.join(declarations)} }}"


def build_stylesheet(theme: dict[str, Any], styles: dict[str, dict[str, Any]]) -> str:
    """Assemble la feuille CSS complète : @font-face, tokens, clair/sombre, preset et styles."""
    meta = resolve_theme_meta(theme)
    preset = meta["preset"]
    density = meta["density"]

    primary = str(theme.get("primary", "#2563EB"))
    surface = str(theme.get("surface", "#FFFFFF"))
    radius = RADIUS_SCALE.get(str(theme.get("radius", "md")), "0.5rem")

    font_faces, font_sans, font_mono = build_font_css(
        font_spec=str(theme["font"]) if "font" in theme else None,
        font_mono_spec=str(theme["font_mono"]) if "font_mono" in theme else None,
        preset=preset,
    )

    density_lines = "\n".join(
        f"  {var}: {val};" for var, val in DENSITY_TOKENS[density].items()
    )

    # Supporte à la fois le thème par défaut (light/dark/auto) et la bascule runtime session.set_theme()
    root_vars = f"""
:root {{
  --rui-primary: {primary};
  --rui-bg: #f8fafc;
  --rui-surface: {surface};
  --rui-text: #0f172a;
  --rui-muted: #64748b;
  --rui-border: #e2e8f0;
  --rui-danger: #dc2626;
  --rui-radius: {radius};
  --rui-font-sans: {font_sans};
  --rui-font-mono: {font_mono};
{density_lines}
}}
html[data-theme="dark"] {{{DARK_MODE_VARS}}}
@media (prefers-color-scheme: dark) {{
  html[data-theme="auto"] {{{DARK_MODE_VARS}}}
}}
"""

    if preset == "material":
        preset_css = MATERIAL_CSS
    elif preset == "linear":
        preset_css = LINEAR_CSS
    else:
        preset_css = ""
    custom_styles = "\n".join(
        _compile_style_rule(name, rules) for name, rules in styles.items()
    )

    parts = [font_faces, root_vars, BASE_CSS, preset_css, custom_styles]
    return "\n".join(part for part in parts if part)


__all__ = [
    "BUNDLED_FONTS",
    "DENSITY_TOKENS",
    "RADIUS_SCALE",
    "SHADOW_SCALE",
    "SPACING_SCALE",
    "STATIC_FONTS_DIR",
    "STYLE_KEYS",
    "SYSTEM_FONTS",
    "THEME_KEYS",
    "THEME_MODES",
    "VALID_DENSITIES",
    "VALID_FONT_NAMES",
    "VALID_ICONS",
    "VALID_PRESETS",
    "build_stylesheet",
    "is_valid_font_spec",
    "render_icon_svg",
    "resolve_theme_meta",
]