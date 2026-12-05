from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# Emplacement des polices .woff2 embarquées dans le package Real UI
STATIC_FONTS_DIR = Path(__file__).resolve().parent.parent / "static" / "fonts"

# Extensions autorisées pour une police personnalisée locale (./assets/...)
CUSTOM_FONT_FORMATS: dict[str, str] = {
    ".woff2": "woff2",
    ".woff": "woff",
    ".ttf": "truetype",
    ".otf": "opentype",
}

# Catégorie A : Polices système natives (0 Ko, 0 ms)
SYSTEM_FONTS: dict[str, str] = {
    "system": 'system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
    "verdana": "Verdana, Geneva, Tahoma, sans-serif",
    "georgia": 'Georgia, "Times New Roman", Times, serif',
    "mono-system": 'ui-monospace, SFMono-Regular, Menlo, Consolas, "Courier New", monospace',
}


@dataclass(frozen=True)
class BundledFont:
    """Description d'une police open-source embarquée en local (.woff2)."""

    family: str
    filename: str
    local_names: tuple[str, ...]
    fallback: str
    weight_range: str = "100 900"


# Catégorie B : Polices stars open-source (SIL OFL) servies depuis /_realui/fonts/
BUNDLED_FONTS: dict[str, BundledFont] = {
    "inter": BundledFont(
        family="RealUI Inter",
        filename="Inter-Variable.woff2",
        local_names=("Inter",),
        fallback='system-ui, -apple-system, "Segoe UI", sans-serif',
    ),
    "roboto": BundledFont(
        family="RealUI Roboto",
        filename="RobotoFlex-Variable.woff2",
        local_names=("Roboto Flex", "Roboto"),
        fallback='system-ui, -apple-system, "Segoe UI", sans-serif',
    ),
    "cascadia": BundledFont(
        family="RealUI Cascadia",
        filename="CascadiaMono-Variable.woff2",
        local_names=("Cascadia Mono", "Cascadia Code"),
        fallback='ui-monospace, Consolas, "Courier New", monospace',
        weight_range="200 700",
    ),
}

VALID_FONT_NAMES: set[str] = set(SYSTEM_FONTS.keys()) | set(BUNDLED_FONTS.keys())


def is_custom_font_path(value: str) -> bool:
    """Vérifie si la valeur désigne un fichier de police local (ex: ./assets/fonts/X.woff2)."""
    lower = value.strip().lower()
    has_valid_ext = any(lower.endswith(ext) for ext in CUSTOM_FONT_FORMATS)
    return has_valid_ext and (lower.startswith("./") or lower.startswith("assets/"))


def is_valid_font_spec(value: object) -> bool:
    """Valide un nom de police intégré ou un chemin de police locale."""
    if not isinstance(value, str) or not value.strip():
        return False
    return value in VALID_FONT_NAMES or is_custom_font_path(value)


def _normalize_asset_url(custom_path: str) -> tuple[str, str]:
    """Convertit './assets/fonts/MaPolice.woff2' en URL '/_realui/assets/fonts/MaPolice.woff2'."""
    cleaned = custom_path.strip().replace("\\", "/")
    if cleaned.startswith("./"):
        cleaned = cleaned[2:]
    if cleaned.startswith("assets/"):
        cleaned = cleaned[len("assets/") :]
    ext = Path(cleaned).suffix.lower()
    fmt = CUSTOM_FONT_FORMATS.get(ext, "woff2")
    return f"/_realui/assets/{cleaned}", fmt


def _resolve_single_font(spec: str, custom_family_name: str) -> tuple[str, str]:
    """Retourne (règle_@font-face, pile_css) pour un nom de police ou un chemin local."""
    # 1. Police système native
    if spec in SYSTEM_FONTS:
        return "", SYSTEM_FONTS[spec]

    # 2. Police embarquée Real UI (avec repli gracieux si le .woff2 n'est pas encore téléchargé)
    if spec in BUNDLED_FONTS:
        font = BUNDLED_FONTS[spec]
        local_srcs = [f'local("{name}")' for name in font.local_names]
        file_exists = (STATIC_FONTS_DIR / font.filename).exists()

        if file_exists:
            local_srcs.append(
                f'url("/_realui/fonts/{font.filename}") format("woff2")'
            )
            face_css = (
                "@font-face {\n"
                f'  font-family: "{font.family}";\n'
                f'  src: {", ".join(local_srcs)};\n'
                f"  font-weight: {font.weight_range};\n"
                "  font-style: normal;\n"
                "  font-display: swap;\n"
                "}"
            )
            return face_css, f'"{font.family}", {font.fallback}'

        # Sans fichier .woff2 sur le disque, on utilise les noms locaux + repli OS sans erreur 404
        local_stack = ", ".join(f'"{name}"' for name in font.local_names)
        return "", f"{local_stack}, {font.fallback}"

    # 3. Police personnalisée du développeur (dossier assets/)
    if is_custom_font_path(spec):
        url, fmt = _normalize_asset_url(spec)
        face_css = (
            "@font-face {\n"
            f'  font-family: "{custom_family_name}";\n'
            f'  src: url("{url}") format("{fmt}");\n'
            "  font-weight: 100 900;\n"
            "  font-style: normal;\n"
            "  font-display: swap;\n"
            "}"
        )
        return face_css, f'"{custom_family_name}", {SYSTEM_FONTS["system"]}'

    return "", SYSTEM_FONTS["system"]


def build_font_css(
    font_spec: str | None,
    font_mono_spec: str | None,
    preset: str = "real",
) -> tuple[str, str, str]:
    """
    Génère les blocs @font-face ainsi que les piles CSS sans-serif et monospace.
    Police sans-serif par défaut selon le preset :
      - 'material' -> 'roboto'
      - 'linear'   -> 'inter'
      - 'real'     -> 'system'
    """
    default_sans = (
        "roboto" if preset == "material" else ("inter" if preset == "linear" else "system")
    )
    chosen_sans = font_spec or default_sans
    chosen_mono = font_mono_spec or "cascadia"

    sans_face, sans_stack = _resolve_single_font(chosen_sans, "RealUI Custom Sans")
    mono_face, mono_stack = _resolve_single_font(chosen_mono, "RealUI Custom Mono")

    faces = "\n".join(part for part in (sans_face, mono_face) if part)
    return faces, sans_stack, mono_stack