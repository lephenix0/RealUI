from __future__ import annotations

import importlib.resources as pkg_resources
from pathlib import Path

from realui.design import VALID_PRESETS
from realui.project import load_project

# Nom du dossier d'extension installé dans VS Code / Antigravity
EXTENSION_DIR_NAME = "realui-language-1.0.0"

# Police sans-serif adaptée automatiquement à chaque preset lors de `realui init`
_PRESET_DEFAULT_FONTS: dict[str, str] = {
    "linear": "inter",
    "material": "roboto",
    "real": "system",
}


def init_project(
    target: str | Path = "ui",
    *,
    preset: str = "linear",
    force: bool = False,
) -> list[Path]:
    """
    Génère un dossier frontend Real UI autonome (`ui/` par défaut) sans aucun fichier `.py`.
    Vérifie le nom cible (refuse `realui/` pour éviter tout conflit avec `import realui`),
    copie les gabarits `.realui` + `logo.svg` et valide le projet généré via `load_project()`.
    """
    if preset not in VALID_PRESETS:
        choices = ", ".join(sorted(VALID_PRESETS))
        raise ValueError(f"Preset inconnu : {preset!r} (valeurs autorisées : {choices}).")

    target_path = Path(target).resolve()

    # Empêche de créer un dossier nommé `realui/` qui masquerait le package `import realui`
    if target_path.name.lower() == "realui":
        raise ValueError(
            "Le nom 'realui' est interdit car il entrerait en conflit avec `import realui` en Python. "
            "Utilisez plutôt `ui` (ex: `realui init ui`)."
        )

    if target_path.exists():
        if not target_path.is_dir():
            raise FileExistsError(
                f"Un fichier existe déjà à cet emplacement : {target_path}."
            )
        if any(target_path.iterdir()) and not force:
            raise FileExistsError(
                f"Le dossier {target_path} existe déjà et n'est pas vide. "
                "Utilisez `--force` pour écraser ou choisissez un autre nom."
            )

    pkg_root = pkg_resources.files("realui")
    tpl_root = pkg_root.joinpath("templates", "init")
    logo_resource = pkg_root.joinpath("static", "logo.svg")

    font_name = _PRESET_DEFAULT_FONTS.get(preset, "inter")

    # Crée l'arborescence frontend pure (aucun fichier Python)
    (target_path / "components").mkdir(parents=True, exist_ok=True)
    (target_path / "screens").mkdir(parents=True, exist_ok=True)
    (target_path / "assets").mkdir(parents=True, exist_ok=True)

    created: list[Path] = []

    theme_src = tpl_root.joinpath("theme.realui").read_text(encoding="utf-8")
    theme_rendered = theme_src.replace("__PRESET__", preset).replace("__FONT__", font_name)
    theme_dest = target_path / "theme.realui"
    theme_dest.write_text(theme_rendered, encoding="utf-8")
    created.append(theme_dest)

    sidebar_src = tpl_root.joinpath("components", "sidebar.realui").read_text(
        encoding="utf-8"
    )
    sidebar_dest = target_path / "components" / "sidebar.realui"
    sidebar_dest.write_text(sidebar_src, encoding="utf-8")
    created.append(sidebar_dest)

    home_src = tpl_root.joinpath("screens", "home.realui").read_text(encoding="utf-8")
    home_dest = target_path / "screens" / "home.realui"
    home_dest.write_text(home_src, encoding="utf-8")
    created.append(home_dest)

    logo_dest = target_path / "assets" / "logo.svg"
    logo_dest.write_bytes(logo_resource.read_bytes())
    created.append(logo_dest)

    # Contrôle immédiat que le projet généré est valide et sans erreur
    project = load_project(target_path)
    if project.global_errors or project.component_errors or project.screen_errors:
        raise RuntimeError(
            "Le projet généré contient une erreur de validation inattendue."
        )

    return created


def setup_editor(
    editor: str = "auto", *, home_dir: Path | None = None
) -> list[tuple[str, Path]]:
    """
    Installe l'extension locale de coloration syntaxique `.realui` dans VS Code et/ou Antigravity.
    En mode `auto`, seuls les éditeurs dont le dossier de configuration (`~/.vscode` ou
    `~/.antigravity`) existe déjà sont ciblés ; si aucun n'existe, retourne `[]` sans erreur.
    """
    valid_editors = {"auto", "vscode", "antigravity", "all"}
    if editor not in valid_editors:
        raise ValueError(
            f"Éditeur inconnu : {editor!r} (valeurs autorisées : auto, vscode, antigravity, all)."
        )

    home = (home_dir or Path.home()).resolve()
    candidates: dict[str, tuple[Path, Path]] = {
        "vscode": (
            home / ".vscode",
            home / ".vscode" / "extensions" / EXTENSION_DIR_NAME,
        ),
        "antigravity": (
            home / ".antigravity",
            home / ".antigravity" / "extensions" / EXTENSION_DIR_NAME,
        ),
    }

    if editor == "auto":
        targets = [
            (name, dest)
            for name, (parent_dir, dest) in candidates.items()
            if parent_dir.is_dir()
        ]
    elif editor == "all":
        targets = [(name, dest) for name, (_p, dest) in candidates.items()]
    else:
        targets = [(editor, candidates[editor][1])]

    if not targets:
        return []

    ext_root = pkg_resources.files("realui").joinpath("editor_extension")
    rel_files = (
        ("package.json",),
        ("extension.js",),
        ("README.md",),
        ("language-configuration.json",),
        ("syntaxes", "realui.tmLanguage.json"),
        ("icons", "realui.svg"),
        ("icons", "icon.png"),
    )
    payloads = {
        parts: ext_root.joinpath(*parts).read_bytes() for parts in rel_files
    }

    installed: list[tuple[str, Path]] = []
    for editor_name, dest_dir in targets:
        dest_dir.mkdir(parents=True, exist_ok=True)
        for parts, data in payloads.items():
            out_file = dest_dir.joinpath(*parts)
            out_file.parent.mkdir(parents=True, exist_ok=True)
            out_file.write_bytes(data)
        installed.append((editor_name, dest_dir))

    return installed
