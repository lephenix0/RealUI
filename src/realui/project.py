from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from realui.parser import Document, Node, RealUISyntaxError, parse_file, parse_source
from realui.validator import validate_document, validate_indentation

# Détecte les déclarations racine `component <nom> {` dans les fichiers de `ui/components/`
COMPONENT_HEADER_RE = re.compile(
    r"^component(\s+[a-zA-Z_][a-zA-Z0-9_-]*\s*\{)", re.MULTILINE
)


@dataclass
class ComponentDef:
    """Représente un composant réutilisable isolé avec ses styles locaux préfixés."""

    name: str
    nodes: list[Node]
    styles: dict[str, dict[str, Any]]
    source_file: str


@dataclass
class RealUIProject:
    """
    Représentation complète et agnostique d'un projet Real UI
    (fichier unique `.realui` ou dossier modulaire `ui/`).
    Aucune balise HTML ni règle CSS brute n'est stockée ici : l'arbre reste 100 % AST pur.
    """

    root_path: Path
    is_directory: bool
    theme: dict[str, Any] = field(default_factory=dict)
    styles: dict[str, dict[str, Any]] = field(default_factory=dict)
    screens: dict[str, Node] = field(default_factory=dict)
    components: dict[str, ComponentDef] = field(default_factory=dict)
    screen_errors: dict[str, RealUISyntaxError] = field(default_factory=dict)
    component_errors: dict[str, RealUISyntaxError] = field(default_factory=dict)
    global_errors: list[RealUISyntaxError] = field(default_factory=list)
    default_screen: str | None = None

    @property
    def filename(self) -> str:
        """Retourne le chemin racine sous forme de chaîne (compatible avec `Document.filename`)."""
        return str(self.root_path)

    def watched_paths(self) -> list[Path]:
        """Retourne les chemins à surveiller par le Hot Reload."""
        return [self.root_path]


def _slug(name: str) -> str:
    """Normalise un nom d'écran ou de composant pour former un préfixe de style sûr."""
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", name).strip("_") or "mod"


def _rewrite_scoped_styles(
    node: Node, local_style_names: set[str], prefix: str
) -> Node:
    """
    Réécrit récursivement les noms locaux dans `apply="..."` avec le préfixe du fichier
    (ex: `box` -> `s_home__box` ou `c_navbar__bar_box`) tout en laissant intacts les styles globaux
    et en préservant exactement les coordonnées AST (`line`, `col`, `end_line`, `end_col`).
    """
    new_props = dict(node.props)
    if "apply" in new_props and isinstance(new_props["apply"], str):
        rewritten = [
            f"{prefix}__{name}" if name in local_style_names else name
            for name in new_props["apply"].split()
        ]
        new_props["apply"] = " ".join(rewritten)

    new_children = [
        _rewrite_scoped_styles(child, local_style_names, prefix)
        for child in node.children
    ]
    return Node(
        tag=node.tag,
        text=node.text,
        props=new_props,
        children=new_children,
        line=node.line,
        col=node.col,
        end_line=node.end_line,
        end_col=node.end_col,
    )


def _scope_styles_dict(
    styles: dict[str, dict[str, Any]], prefix: str
) -> dict[str, dict[str, Any]]:
    """Préfixe toutes les clés de styles locaux d'un fichier pour éviter toute collision."""
    return {f"{prefix}__{name}": dict(rules) for name, rules in styles.items()}


def load_project(path: str | Path) -> RealUIProject:
    """
    Charge indifféremment :
      1. Un fichier unique `.realui` (mode historique 100 % rétrocompatible).
      2. Un dossier modulaire `ui/` organisé en :
         - `ui/theme.realui`        : thème global et styles partagés
         - `ui/components/*.realui` : composants réutilisables (`component <nom> { ... }`)
         - `ui/screens/*.realui`    : écrans isolés (`screen <nom> { ... }`)

    Chaque composant et chaque écran est analysé et validé dans un bloc isolé afin qu'une
    erreur de syntaxe dans un fichier n'empêche jamais le chargement des autres fichiers.
    """
    target = Path(path).resolve()

    # Mode 1 : Fichier unique `.realui` (délégué directement au parseur strict historique)
    if target.is_file():
        doc = parse_file(target, strict=True)
        return RealUIProject(
            root_path=target,
            is_directory=False,
            theme=dict(doc.theme),
            styles=dict(doc.styles),
            screens=dict(doc.screens),
            default_screen=next(iter(doc.screens), None),
        )

    if not target.is_dir():
        raise FileNotFoundError(f"Chemin Real UI introuvable : {target}")

    project = RealUIProject(root_path=target, is_directory=True)

    # Étape 1 : Chargement du thème global et des styles partagés (`ui/theme.realui`)
    theme_file = target / "theme.realui"
    global_style_names: set[str] = set()
    if theme_file.is_file():
        try:
            src = theme_file.read_text(encoding="utf-8")
            validate_indentation(src, filename=str(theme_file))
            theme_doc = parse_source(src, filename=str(theme_file), strict=False)
            validate_document(theme_doc)
            project.theme = dict(theme_doc.theme)
            project.styles.update(theme_doc.styles)
            global_style_names = set(theme_doc.styles.keys())
        except RealUISyntaxError as err:
            project.global_errors.append(err)

    # Étape 2 : Inventaire des fichiers dans `components/` et `screens/`
    comp_dir = target / "components"
    screens_dir = target / "screens"
    comp_files = sorted(comp_dir.glob("*.realui")) if comp_dir.is_dir() else []
    screen_files = sorted(screens_dir.glob("*.realui")) if screens_dir.is_dir() else []

    raw_components: list[tuple[Path, Document]] = []
    raw_screens: list[tuple[Path, Document]] = []
    discovered_components: set[str] = set()
    discovered_screens: set[str] = set()

    # Pré-parsing isolé de chaque composant (`component <nom> {` -> `screen <nom> {`)
    for comp_path in comp_files:
        comp_fallback_name = comp_path.stem
        try:
            raw_src = comp_path.read_text(encoding="utf-8")
            validate_indentation(raw_src, filename=str(comp_path))
            # Remplace uniquement l'en-tête racine sans décaler aucun numéro de ligne
            normalized_src = COMPONENT_HEADER_RE.sub(r"screen\1", raw_src)
            comp_doc = parse_source(normalized_src, filename=str(comp_path), strict=False)
            if not comp_doc.screens:
                raise RealUISyntaxError(
                    "Un fichier dans components/ doit déclarer un bloc `component <nom> { ... }`.",
                    str(comp_path),
                    1,
                    1,
                )
            discovered_components.update(comp_doc.screens.keys())
            raw_components.append((comp_path, comp_doc))
        except RealUISyntaxError as err:
            # Isole l'erreur du composant tout en gardant son nom connu pour laisser l'IR afficher l'error_boundary
            project.component_errors[comp_fallback_name] = err
            discovered_components.add(comp_fallback_name)

    # Pré-parsing isolé de chaque écran dans `screens/`
    for screen_path in screen_files:
        screen_fallback_name = screen_path.stem
        try:
            raw_src = screen_path.read_text(encoding="utf-8")
            validate_indentation(raw_src, filename=str(screen_path))
            screen_doc = parse_source(raw_src, filename=str(screen_path), strict=False)
            if not screen_doc.screens:
                raise RealUISyntaxError(
                    "Un fichier dans screens/ doit déclarer au moins un bloc `screen <nom> { ... }`.",
                    str(screen_path),
                    1,
                    1,
                )
            discovered_screens.update(screen_doc.screens.keys())
            raw_screens.append((screen_path, screen_doc))
        except RealUISyntaxError as err:
            # Isole l'erreur de cet écran sans invalider les boutons `navigate` des autres écrans
            project.screen_errors[screen_fallback_name] = err
            discovered_screens.add(screen_fallback_name)

    # Étape 3 : Validation croisée et scoping automatique des styles de chaque composant
    for comp_path, comp_doc in raw_components:
        try:
            validate_document(
                comp_doc,
                known_screens=discovered_screens,
                known_components=discovered_components,
                global_styles=global_style_names,
            )
            local_names = set(comp_doc.styles.keys())
            for comp_name, wrapper_node in comp_doc.screens.items():
                prefix = f"c_{_slug(comp_name)}"
                scoped_styles = _scope_styles_dict(comp_doc.styles, prefix)
                scoped_children = [
                    _rewrite_scoped_styles(child, local_names, prefix)
                    for child in wrapper_node.children
                ]
                project.styles.update(scoped_styles)
                project.components[comp_name] = ComponentDef(
                    name=comp_name,
                    nodes=scoped_children,
                    styles=scoped_styles,
                    source_file=str(comp_path),
                )
        except RealUISyntaxError as err:
            for comp_name in comp_doc.screens or {comp_path.stem: None}:
                project.component_errors[comp_name] = err

    # Étape 4 : Validation croisée et scoping automatique des styles de chaque écran
    for screen_path, screen_doc in raw_screens:
        try:
            validate_document(
                screen_doc,
                known_screens=discovered_screens,
                known_components=discovered_components,
                global_styles=global_style_names,
            )
            local_names = set(screen_doc.styles.keys())
            for screen_name, screen_node in screen_doc.screens.items():
                prefix = f"s_{_slug(screen_name)}"
                scoped_styles = _scope_styles_dict(screen_doc.styles, prefix)
                scoped_node = _rewrite_scoped_styles(screen_node, local_names, prefix)
                project.styles.update(scoped_styles)
                project.screens[screen_name] = scoped_node
        except RealUISyntaxError as err:
            for screen_name in screen_doc.screens or {screen_path.stem: None}:
                project.screen_errors[screen_name] = err

    # Étape 5 : Choix de l'écran par défaut (`home` en priorité, sinon le premier écran trouvé)
    if "home" in project.screens or "home" in project.screen_errors:
        project.default_screen = "home"
    elif project.screens:
        project.default_screen = next(iter(project.screens))
    elif project.screen_errors:
        project.default_screen = next(iter(project.screen_errors))

    return project
