from __future__ import annotations

import difflib
from typing import Any

from realui.design import (
    RADIUS_SCALE,
    SHADOW_SCALE,
    SPACING_SCALE,
    STYLE_KEYS,
    THEME_KEYS,
    THEME_MODES,
    VALID_DENSITIES,
    VALID_FONT_NAMES,
    VALID_ICONS,
    VALID_PRESETS,
    is_valid_font_spec,
)
from realui.parser import Document, Node, RealUISyntaxError

# Pas d'indentation officiel de Real UI (2 espaces par niveau d'imbrication)
INDENT_STEP = 2
FORMAT_HINT = "(appuyez sur 'f' ou lancez 'realui fmt')"

# Composants reconnus et leurs règles : (peut_avoir_enfants, props_spécifiques_autorisées)
COMPONENT_SPECS: dict[str, tuple[bool, set[str]]] = {
    "screen": (True, {"name", "layout", "align"}),
    "header": (True, {"layout", "align"}),
    "body": (True, {"layout", "align"}),
    "card": (True, {"layout", "align"}),
    "row": (True, {"layout", "align"}),
    "column": (True, {"layout", "align"}),
    "title": (False, {"size", "weight", "tone", "mono"}),
    "text": (False, {"size", "weight", "tone", "mono"}),
    "label": (False, {"for", "size", "weight", "tone"}),
    "badge": (False, {"size", "weight", "tone", "variant", "mono"}),
    "input": (False, {"type", "label", "placeholder", "value", "required", "disabled", "error"}),
    "textarea": (False, {"label", "placeholder", "value", "rows", "required", "disabled", "error"}),
    "select": (True, {"label", "value", "action", "required", "disabled", "error"}),
    "option": (False, {"value", "selected", "disabled"}),
    "checkbox": (False, {"checked", "action", "disabled"}),
    "switch": (False, {"checked", "action", "disabled"}),
    "button": (False, {"action", "variant", "size", "navigate", "arg", "type", "disabled"}),
    "icon": (False, {"size"}),
    "code": (False, {"title", "language", "copyable"}),
    "use": (False, set()),
    # Formulaires groupés
    "form": (True, {"action"}),
    # Composants SaaS structurants (barre latérale, tableau de données, onglets, modale)
    "shell": (True, set()),
    "sidebar": (True, {"title", "subtitle", "width", "collapsible"}),
    "sidebar_footer": (True, {"layout", "align"}),
    "avatar": (False, {"name", "role", "size", "action", "navigate", "arg"}),
    "nav_item": (
        False,
        {"icon", "icon_checked", "navigate", "action", "arg", "badge", "active", "checked"},
    ),
    "table": (True, {"striped", "hover", "compact"}),
    "columns": (True, set()),
    "col": (False, {"align", "width"}),
    "table_row": (True, {"action", "arg", "active"}),
    "cell": (True, {"align", "weight", "tone"}),
    "table_empty": (False, set()),
    "tabs": (True, {"active", "action", "variant"}),
    "tab": (True, {"label", "badge", "icon"}),
    "modal": (True, {"open", "title", "size", "close_action"}),
}

COMMON_PROPS: set[str] = {"id", "apply", "hidden", "padding", "gap", "shadow", "rounded"}

# Attributs booléens reconnus (acceptent true/false ou une expression dynamique {var})
BOOL_PROPS: set[str] = {
    "hidden",
    "checked",
    "selected",
    "mono",
    "collapsible",
    "active",
    "striped",
    "hover",
    "compact",
    "open",
    "required",
    "disabled",
    "copyable",
}

ENUM_VALUES: dict[str, set[str]] = {
    "layout": {"column", "row"},
    "align": {"start", "center", "end", "between"},
    "size": {"sm", "md", "lg", "xl"},
    "weight": {"normal", "medium", "bold"},
    "tone": {"muted", "primary", "danger"},
    "variant": {"primary", "secondary", "success", "danger"},
    "type": {"text", "password", "email", "number", "search", "tel", "url"},
    "padding": set(SPACING_SCALE.keys()),
    "shadow": set(SHADOW_SCALE.keys()),
    "rounded": set(RADIUS_SCALE.keys()),
}

# Énumérations spécifiques par couple (composant, attribut), prioritaires sur ENUM_VALUES
TAG_ENUM_VALUES: dict[tuple[str, str], set[str]] = {
    ("sidebar", "width"): {"sm", "md", "lg"},
    ("col", "width"): {"auto", "sm", "md", "lg"},
    ("col", "align"): {"left", "center", "right"},
    ("cell", "align"): {"left", "center", "right"},
    ("cell", "tone"): {"default", "muted", "primary", "danger"},
    ("tabs", "variant"): {"underline", "pills"},
    ("modal", "size"): {"sm", "md", "lg"},
    ("button", "type"): {"button", "submit", "reset"},
    ("button", "variant"): {"primary", "secondary", "success", "danger", "ghost"},
    ("button", "size"): {"sm", "md", "lg"},
    ("avatar", "size"): {"sm", "md", "lg"},
}

# Modificateurs utilitaires intégrés acceptés par l'attribut `apply`
BUILTIN_APPLY_CLASSES: set[str] = {"collapsed-only", "sidebar-footer", "kpi-grid"}


def _is_dynamic_expr(value: Any) -> bool:
    """Retourne True si une chaîne contient une interpolation dynamique {variable}."""
    return isinstance(value, str) and "{" in value and "}" in value


def _extract_code_without_strings_or_comments(
    line: str, in_block_comment: bool
) -> tuple[str, bool, bool]:
    """Extrait la partie code d'une ligne en ignorant chaînes et commentaires."""
    result: list[str] = []
    i = 0
    length = len(line)
    in_string = False

    while i < length:
        ch = line[i]
        nxt = line[i + 1] if i + 1 < length else ""

        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
            else:
                i += 1
            continue

        if in_string:
            if ch == "\\" and i + 1 < length:
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue

        if ch == "#" or (ch == "/" and nxt == "/"):
            break

        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue

        if ch == '"':
            in_string = True
            result.append('"')
            i += 1
            continue

        result.append(ch)
        i += 1

    code = "".join(result).strip()
    return code, in_block_comment, len(code) == 0


def validate_indentation(source: str, filename: str = "<memory>") -> None:
    """Vérifie l'indentation stricte (2 espaces par niveau, zéro tabulation)."""
    depth = 0
    in_block_comment = False

    for line_no, raw_line in enumerate(source.splitlines(), start=1):
        if not raw_line.strip():
            continue

        leading_len = len(raw_line) - len(raw_line.lstrip(" \t"))
        leading = raw_line[:leading_len]

        if "\t" in leading:
            raise RealUISyntaxError(
                f"Tabulation interdite : utilisez 2 espaces par niveau {FORMAT_HINT}.",
                filename,
                line_no,
                1,
            )

        code, in_block_comment, is_comment_only = _extract_code_without_strings_or_comments(
            raw_line, in_block_comment
        )
        if is_comment_only:
            continue

        if "{" in code:
            after_brace = code.split("{", 1)[1].strip()
            if after_brace:
                raise RealUISyntaxError(
                    f"Un bloc '{{' doit aller à la ligne avant son contenu {FORMAT_HINT}.",
                    filename,
                    line_no,
                    raw_line.find("{") + 1,
                )

        if "}" in code and code != "}":
            raise RealUISyntaxError(
                f"L'accolade fermante '}}' doit être seule sur sa ligne {FORMAT_HINT}.",
                filename,
                line_no,
                raw_line.find("}") + 1,
            )

        if code == "}":
            depth = max(0, depth - 1)

        expected_indent = depth * INDENT_STEP
        if leading_len != expected_indent:
            raise RealUISyntaxError(
                f"Indentation invalide : {expected_indent} espace(s) attendu(s), "
                f"{leading_len} trouvé(s) {FORMAT_HINT}.",
                filename,
                line_no,
                1,
            )

        if code.endswith("{"):
            depth += 1


def _suggest(name: str, valid_names: set[str]) -> str:
    """Propose le mot-clé valide le plus proche en cas de faute de frappe."""
    matches = difflib.get_close_matches(name, sorted(valid_names), n=1, cutoff=0.6)
    return f" Vouliez-vous dire '{matches[0]}' ?" if matches else ""


def _validate_prop_value(
    tag: str, key: str, value: Any, filename: str, line: int, col: int
) -> None:
    """Vérifie le type et la valeur autorisée d'un attribut de composant."""
    if _is_dynamic_expr(value):
        return

    # L'attribut `active` sur `tabs` désigne un identifiant d'onglet texte (pas un booléen)
    if (
        key in BOOL_PROPS
        and not (tag == "tabs" and key == "active")
        and not isinstance(value, bool)
    ):
        raise RealUISyntaxError(
            f"L'attribut '{key}' attend un booléen (true ou false).",
            filename,
            line,
            col,
        )

    if key == "gap" and not isinstance(value, int):
        raise RealUISyntaxError(
            "L'attribut 'gap' attend un nombre entier (ex: gap=4).",
            filename,
            line,
            col,
        )

    if key == "rows" and (not isinstance(value, int) or value <= 0):
        raise RealUISyntaxError(
            "L'attribut 'rows' attend un entier positif (ex: rows=4).",
            filename,
            line,
            col,
        )

    if tag == "icon" and key == "size":
        if not isinstance(value, int) or value <= 0:
            raise RealUISyntaxError(
                "L'attribut 'size' sur 'icon' attend un entier positif (ex: size=24).",
                filename,
                line,
                col,
            )
        return

    allowed = TAG_ENUM_VALUES.get((tag, key)) or ENUM_VALUES.get(key)
    if allowed is not None:
        if not isinstance(value, str) or value not in allowed:
            choices = ", ".join(sorted(allowed))
            raise RealUISyntaxError(
                f"Valeur invalide pour '{key}' sur '{tag}' : {value!r} (valeurs autorisées : {choices}).",
                filename,
                line,
                col,
            )


def _validate_node(
    node: Node,
    doc: Document,
    seen_ids: set[str],
    parent_tag: str | None = None,
    parent_line: int | None = None,
    known_screens: set[str] | None = None,
    known_components: set[str] | None = None,
    global_styles: set[str] | None = None,
) -> None:
    """Valide récursivement un composant ou une directive (@for, @if) et ses enfants."""
    if parent_line is not None and node.line == parent_line:
        raise RealUISyntaxError(
            f"L'élément '{node.tag}' doit être placé sur sa propre ligne.",
            doc.filename,
            node.line,
            node.col,
        )

    if node.tag in ("@for", "@if"):
        last_child_line: int | None = None
        for child in node.children:
            if last_child_line is not None and child.line == last_child_line:
                raise RealUISyntaxError(
                    f"Un seul composant par ligne est autorisé ('{child.tag}' est collé au précédent).",
                    doc.filename,
                    child.line,
                    child.col,
                )
            last_child_line = child.line
            # Propage les références inter-fichiers (écrans, composants, styles globaux) aux enfants
            _validate_node(
                child,
                doc,
                seen_ids,
                parent_tag=parent_tag,
                parent_line=node.line,
                known_screens=known_screens,
                known_components=known_components,
                global_styles=global_styles,
            )
        return

    if node.tag == "use":
        # La directive `use` n'accepte pas de bloc enfant : toutes les données passent par ses props
        if node.children:
            raise RealUISyntaxError(
                "La directive 'use' ne peut pas contenir de composants enfants.",
                doc.filename,
                node.line,
                node.col,
            )
        comp_name = (node.text or "").strip()
        if not comp_name:
            raise RealUISyntaxError(
                "La directive 'use' attend un nom de composant (ex: use \"navbar\").",
                doc.filename,
                node.line,
                node.col,
            )
        if (
            known_components is not None
            and not _is_dynamic_expr(comp_name)
            and comp_name not in known_components
        ):
            hint = _suggest(comp_name, known_components)
            raise RealUISyntaxError(
                f"Composant introuvable dans use : '{comp_name}'.{hint}",
                doc.filename,
                node.line,
                node.col,
            )
        # Les attributs libres sur `use` servent de props/variables locales au composant : on ne les rejette pas
        return

    if node.tag not in COMPONENT_SPECS:
        hint = _suggest(node.tag, set(COMPONENT_SPECS.keys()))
        raise RealUISyntaxError(
            f"Composant inconnu : '{node.tag}'.{hint}",
            doc.filename,
            node.line,
            node.col,
        )

    if node.tag == "option" and parent_tag != "select":
        raise RealUISyntaxError(
            "Le composant 'option' doit être placé directement dans un bloc 'select'.",
            doc.filename,
            node.line,
            node.col,
        )

    if parent_tag == "select" and node.tag != "option":
        raise RealUISyntaxError(
            f"Un bloc 'select' ne peut contenir que des 'option' (reçu '{node.tag}').",
            doc.filename,
            node.line,
            node.col,
        )

    # Règles d'imbrication strictes pour les tableaux et onglets
    if node.tag == "col" and parent_tag != "columns":
        raise RealUISyntaxError(
            "Le composant 'col' doit être placé directement dans un bloc 'columns'.",
            doc.filename,
            node.line,
            node.col,
        )

    if parent_tag == "columns" and node.tag != "col":
        raise RealUISyntaxError(
            f"Un bloc 'columns' ne peut contenir que des 'col' (reçu '{node.tag}').",
            doc.filename,
            node.line,
            node.col,
        )

    if node.tag == "tab" and parent_tag != "tabs":
        raise RealUISyntaxError(
            "Le composant 'tab' doit être placé directement dans un bloc 'tabs'.",
            doc.filename,
            node.line,
            node.col,
        )

    if node.tag == "sidebar_footer" and parent_tag != "sidebar":
        raise RealUISyntaxError(
            "Le composant 'sidebar_footer' doit être placé directement dans un bloc 'sidebar'.",
            doc.filename,
            node.line,
            node.col,
        )

    # Texte obligatoire pour les feuilles de navigation, tableaux et contrôles de choix
    if node.tag in ("nav_item", "col", "table_empty", "option", "checkbox", "switch") and not (
        node.text or ""
    ).strip():
        raise RealUISyntaxError(
            f"Le composant '{node.tag}' attend un libellé texte non vide.",
            doc.filename,
            node.line,
            node.col,
        )

    # Identifiant obligatoire sur les contrôles de formulaire interactifs
    if node.tag in ("textarea", "select", "checkbox", "switch"):
        ctrl_id = node.props.get("id")
        if not isinstance(ctrl_id, str) or not ctrl_id.strip():
            raise RealUISyntaxError(
                f"Le composant '{node.tag}' requiert un attribut 'id' non vide.",
                doc.filename,
                node.line,
                node.col,
            )

    # Attributs obligatoires sur `tab` et `modal`
    if node.tag == "tab":
        tab_id = node.props.get("id")
        tab_label = node.props.get("label")
        if not isinstance(tab_id, str) or not tab_id.strip():
            raise RealUISyntaxError(
                "Le composant 'tab' requiert un attribut 'id' non vide (ex: tab id=\"overview\" label=\"Vue\").",
                doc.filename,
                node.line,
                node.col,
            )
        if not isinstance(tab_label, str) or not tab_label.strip():
            raise RealUISyntaxError(
                "Le composant 'tab' requiert un attribut 'label' non vide.",
                doc.filename,
                node.line,
                node.col,
            )

    if node.tag == "modal":
        modal_id = node.props.get("id")
        if not isinstance(modal_id, str) or not modal_id.strip():
            raise RealUISyntaxError(
                "Le composant 'modal' requiert un attribut 'id' non vide.",
                doc.filename,
                node.line,
                node.col,
            )

    can_have_children, specific_props = COMPONENT_SPECS[node.tag]
    if not can_have_children and node.children:
        raise RealUISyntaxError(
            f"Le composant '{node.tag}' ne peut pas contenir de composants enfants.",
            doc.filename,
            node.line,
            node.col,
        )

    if node.tag == "icon":
        icon_name = node.text or ""
        if not _is_dynamic_expr(icon_name) and icon_name not in VALID_ICONS:
            hint = _suggest(icon_name, VALID_ICONS)
            choices = ", ".join(sorted(VALID_ICONS))
            raise RealUISyntaxError(
                f"Icône inconnue : '{icon_name}'.{hint} (disponibles : {choices})",
                doc.filename,
                node.line,
                node.col,
            )

    allowed_props = COMMON_PROPS | specific_props
    for key, value in node.props.items():
        if key not in allowed_props:
            hint = _suggest(key, allowed_props)
            raise RealUISyntaxError(
                f"Attribut inconnu '{key}' sur le composant '{node.tag}'.{hint}",
                doc.filename,
                node.line,
                node.col,
            )

        _validate_prop_value(node.tag, key, value, doc.filename, node.line, node.col)

        # Valide les attributs `icon="..."` et `icon_checked="..."`
        if key in ("icon", "icon_checked") and not _is_dynamic_expr(value):
            if not isinstance(value, str) or value not in VALID_ICONS:
                hint = _suggest(str(value), VALID_ICONS)
                choices = ", ".join(sorted(VALID_ICONS))
                raise RealUISyntaxError(
                    f"Icône inconnue dans '{node.tag}' : '{value}'.{hint} (disponibles : {choices})",
                    doc.filename,
                    node.line,
                    node.col,
                )

        if key == "apply" and not _is_dynamic_expr(value):
            if not isinstance(value, str) or not value.strip():
                raise RealUISyntaxError(
                    "L'attribut 'apply' doit contenir au moins un nom de style.",
                    doc.filename,
                    node.line,
                    node.col,
                )
            available_styles = set(doc.styles.keys()) | (global_styles or set()) | BUILTIN_APPLY_CLASSES
            for style_name in value.split():
                if style_name not in available_styles:
                    hint = _suggest(style_name, available_styles)
                    raise RealUISyntaxError(
                        f"Style introuvable dans apply : '{style_name}'.{hint}",
                        doc.filename,
                        node.line,
                        node.col,
                    )

        if key == "navigate" and not _is_dynamic_expr(value):
            valid_screens = known_screens if known_screens is not None else set(doc.screens.keys())
            if not isinstance(value, str) or value not in valid_screens:
                hint = _suggest(str(value), valid_screens)
                raise RealUISyntaxError(
                    f"Écran introuvable dans navigate : '{value}'.{hint}",
                    doc.filename,
                    node.line,
                    node.col,
                )
        if key == "id":
            if not isinstance(value, str) or not value.strip():
                raise RealUISyntaxError(
                    "L'attribut 'id' doit être une chaîne non vide.",
                    doc.filename,
                    node.line,
                    node.col,
                )
            if not _is_dynamic_expr(value):
                if value in seen_ids:
                    raise RealUISyntaxError(
                        f"Identifiant dupliqué dans l'écran : id='{value}'.",
                        doc.filename,
                        node.line,
                        node.col,
                    )
                seen_ids.add(value)

    last_child_line = None
    for child in node.children:
        if last_child_line is not None and child.line == last_child_line:
            raise RealUISyntaxError(
                f"Un seul composant par ligne est autorisé ('{child.tag}' est collé au précédent).",
                doc.filename,
                child.line,
                child.col,
            )
        last_child_line = child.line
        # Propage le contexte de validation modulaire à chaque sous-nœud de l'arbre
        _validate_node(
            child,
            doc,
            seen_ids,
            parent_tag=node.tag,
            parent_line=node.line,
            known_screens=known_screens,
            known_components=known_components,
            global_styles=global_styles,
        )


def validate_document(
    doc: Document,
    known_screens: set[str] | None = None,
    known_components: set[str] | None = None,
    global_styles: set[str] | None = None,
) -> None:
    """
    Valide les blocs theme, style et chaque écran de l'AST.
    En mode modulaire (`ui/`), accepte les noms d'écrans, de composants
    et de styles globaux découverts dans les autres fichiers du projet.
    """
    for key, val in doc.theme.items():
        if key not in THEME_KEYS:
            hint = _suggest(key, THEME_KEYS)
            raise RealUISyntaxError(
                f"Propriété de thème inconnue : '{key}'.{hint}", doc.filename, 1, 1
            )
        if key == "mode" and str(val) not in THEME_MODES:
            raise RealUISyntaxError(
                f"Mode de thème invalide : {val!r} (attendu : light, dark ou auto).",
                doc.filename,
                1,
                1,
            )
        if key == "preset" and str(val) not in VALID_PRESETS:
            choices = ", ".join(sorted(VALID_PRESETS))
            raise RealUISyntaxError(
                f"Preset visuel invalide : {val!r} (attendu : {choices}).",
                doc.filename,
                1,
                1,
            )
        if key == "density" and str(val) not in VALID_DENSITIES:
            choices = ", ".join(sorted(VALID_DENSITIES))
            raise RealUISyntaxError(
                f"Densité invalide : {val!r} (attendu : {choices}).",
                doc.filename,
                1,
                1,
            )
        if key in ("font", "font_mono") and not is_valid_font_spec(val):
            choices = ", ".join(sorted(VALID_FONT_NAMES))
            raise RealUISyntaxError(
                f"Police invalide pour '{key}' : {val!r} "
                f"(intégrées : {choices} ou fichier local ./assets/...woff2).",
                doc.filename,
                1,
                1,
            )
        if key == "radius" and str(val) not in RADIUS_SCALE:
            choices = ", ".join(sorted(RADIUS_SCALE.keys()))
            raise RealUISyntaxError(
                f"Valeur 'radius' invalide dans theme : {val!r} ({choices}).",
                doc.filename,
                1,
                1,
            )

    for style_name, rules in doc.styles.items():
        for key, val in rules.items():
            if key not in STYLE_KEYS:
                hint = _suggest(key, STYLE_KEYS)
                raise RealUISyntaxError(
                    f"Propriété inconnue '{key}' dans le style '{style_name}'.{hint}",
                    doc.filename,
                    1,
                    1,
                )
            if key == "border" and not isinstance(val, bool):
                raise RealUISyntaxError(
                    f"La propriété 'border' dans style '{style_name}' attend true ou false.",
                    doc.filename,
                    1,
                    1,
                )

    for screen_node in doc.screens.values():
        seen_ids: set[str] = set()
        _validate_node(
            screen_node,
            doc,
            seen_ids,
            known_screens=known_screens,
            known_components=known_components,
            global_styles=global_styles,
        )