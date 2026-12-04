from __future__ import annotations

# Échelles officielles d'espacement, d'arrondi et d'ombre
SPACING_SCALE: dict[str, str] = {
    "none": "0",
    "xs": "0.25rem",
    "sm": "0.5rem",
    "md": "1rem",
    "lg": "1.5rem",
    "xl": "2rem",
}

RADIUS_SCALE: dict[str, str] = {
    "none": "0",
    "sm": "0.25rem",
    "md": "0.5rem",
    "lg": "0.75rem",
    "xl": "1rem",
    "full": "9999px",
}

SHADOW_SCALE: dict[str, str] = {
    "none": "none",
    "sm": "0 1px 2px rgba(0, 0, 0, 0.06)",
    "md": "0 4px 12px rgba(0, 0, 0, 0.10)",
    "lg": "0 10px 25px rgba(0, 0, 0, 0.14)",
}

# Densités d'affichage (aérée par défaut, ou compacte pour les logiciels de gestion)
DENSITY_TOKENS: dict[str, dict[str, str]] = {
    "comfortable": {
        "--rui-control-py": "0.625rem",
        "--rui-control-px": "1rem",
        "--rui-font-size": "0.95rem",
        "--rui-card-gap": "1rem",
    },
    "compact": {
        "--rui-control-py": "0.4rem",
        "--rui-control-px": "0.75rem",
        "--rui-font-size": "0.875rem",
        "--rui-card-gap": "0.65rem",
    },
}

VALID_DENSITIES: set[str] = set(DENSITY_TOKENS.keys())
THEME_MODES: set[str] = {"light", "dark", "auto"}

# Clés autorisées dans le bloc racine `theme {}`
THEME_KEYS: set[str] = {
    "primary",
    "surface",
    "radius",
    "mode",
    "preset",
    "font",
    "font_mono",
    "density",
}

# Clés autorisées dans les blocs `style <nom> {}`
STYLE_KEYS: set[str] = {
    "padding",
    "gap",
    "background",
    "border",
    "shadow",
    "rounded",
    "color",
    "width",
    "max-width",
}