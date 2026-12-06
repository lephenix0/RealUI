from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from realui.design import resolve_theme_meta
from realui.parser import Document, Node
from realui.project import ComponentDef, RealUIProject

# Version du contrat JSON IR (partagée entre moteurs de rendu Web et natifs)
IR_SCHEMA_VERSION = "1.0"

# Expression régulière pour les interpolations {variable} ou {item.champ}
INTERP_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_.]*)\}")
# Expression exacte `{variable}` permettant de récupérer la valeur Python typée (ex: bool)
_EXACT_INTERP_RE = re.compile(r"^\{([a-zA-Z_][a-zA-Z0-9_.]*)\}$")

# Attributs normalisés en booléens JSON stricts dans l'IR
_BOOL_PROP_NAMES: tuple[str, ...] = (
    "open",
    "active",
    "striped",
    "hover",
    "compact",
    "collapsible",
    "hidden",
    "checked",
    "mono",
    "required",
    "disabled",
    "copyable",
)

# Clés de mise en forme extraites dans le dictionnaire `style` résolu de chaque nœud
STYLE_PROP_KEYS: set[str] = {
    "padding",
    "gap",
    "shadow",
    "rounded",
    "layout",
    "align",
    "size",
    "weight",
    "tone",
    "variant",
    "mono",
    "width",
}


@dataclass(frozen=True)
class UINode:
    """
    Nœud d'interface abstrait et agnostique de la plateforme.
    Peut être rendu par tout moteur Web ou natif.
    """

    type: str
    id: str | None = None
    text: str | None = None
    props: dict[str, Any] = field(default_factory=dict)
    style: dict[str, Any] = field(default_factory=dict)
    children: list[UINode] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Sérialise le nœud dans un format JSON strict et agnostique."""
        return {
            "type": self.type,
            "id": self.id,
            "text": self.text,
            "props": self.props,
            "style": self.style,
            "children": [child.to_dict() for child in self.children],
        }


@dataclass(frozen=True)
class UIScreenIR:
    """Représentation intermédiaire (IR) complète d'un écran évalué prêt au rendu."""

    screen: str
    theme: dict[str, Any]
    styles: dict[str, dict[str, Any]]
    root: UINode | None
    schema_version: str = IR_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        """Sérialise l'écran entier en JSON universel pour tout client natif ou Web."""
        return {
            "schema_version": self.schema_version,
            "screen": self.screen,
            "theme": self.theme,
            "styles": self.styles,
            "root": self.root.to_dict() if self.root is not None else None,
        }


def _make_error_boundary(title: str, message: str) -> UINode:
    """
    Crée un nœud IR d'erreur isolée (`error_boundary`).
    Empêche une faute dans un écran ou un composant de faire planter le reste de l'application.
    """
    return UINode(
        type="error_boundary",
        text=message,
        props={"title": title},
        style={},
        children=[],
    )


def resolve_path(path: str, ctx: dict[str, Any]) -> Any:
    """Résout un chemin de données (ex: 'task.title') sur des dicts ou objets Python."""
    current: Any = ctx
    for part in path.split("."):
        if current is None:
            return None
        if isinstance(current, dict):
            current = current.get(part)
        elif hasattr(current, part):
            current = getattr(current, part)
        else:
            return None
    return current


def interpolate(text: str, ctx: dict[str, Any]) -> str:
    """Remplace les expressions {variable} par leurs valeurs issues du contexte."""
    if "{" not in text:
        return text

    def _replace(match: re.Match[str]) -> str:
        val = resolve_path(match.group(1), ctx)
        return "" if val is None else str(val)

    return INTERP_RE.sub(_replace, text)


def _resolve_bool_prop(raw_value: Any, ctx: dict[str, Any]) -> bool:
    """
    Évalue proprement un attribut booléen statique ou dynamique (`{var}`).
    Prend en charge les booléens Python directs, les chemins `{flag}` typés dans `ctx`
    et les chaînes textuelles (`"true"`, `"1"`, `"false"`, `"0"`, `""`, etc.).
    """
    if isinstance(raw_value, bool):
        return raw_value
    if isinstance(raw_value, (int, float)):
        return bool(raw_value)
    if not isinstance(raw_value, str):
        return bool(raw_value)

    exact = _EXACT_INTERP_RE.match(raw_value.strip())
    if exact:
        val = resolve_path(exact.group(1), ctx)
        if isinstance(val, bool):
            return val
        if isinstance(val, str):
            raw_str = val.strip().lower()
            if raw_str in ("true", "1", "yes", "on"):
                return True
            if raw_str in ("false", "0", "no", "off", "", "none", "null"):
                return False
            return True
        return bool(val)

    resolved_str = interpolate(raw_value, ctx).strip().lower()
    if resolved_str in ("true", "1", "yes", "on"):
        return True
    if resolved_str in ("false", "0", "no", "off", "", "none", "null"):
        return False
    return True


def eval_condition(condition: str, ctx: dict[str, Any]) -> bool:
    """Évalue une condition @if : `var`, `not var`, `empty(var)` ou `not empty(var)`."""
    expr = condition.strip()
    negated = False
    if expr.startswith("not "):
        negated = True
        expr = expr[4:].strip()

    if expr.startswith("empty(") and expr.endswith(")"):
        val = resolve_path(expr[6:-1].strip(), ctx)
        result = not bool(val)
    else:
        val = resolve_path(expr, ctx)
        result = bool(val)

    return not result if negated else result


def _resolve_node_style(
    props: dict[str, Any], doc_styles: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    """
    Fusionne les blocs `style` référencés via `apply` avec les tokens locaux du nœud.
    Permet aux renderers natifs de styler directement sans parser de CSS.
    """
    merged: dict[str, Any] = {}
    apply_names = str(props.get("apply", "")).split()
    for style_name in apply_names:
        rules = doc_styles.get(style_name)
        if rules:
            merged.update(rules)

    for key in STYLE_PROP_KEYS:
        if key in props:
            merged[key] = props[key]

    return merged


def _evaluate_nodes(
    nodes: list[Node],
    ctx: dict[str, Any],
    doc_styles: dict[str, dict[str, Any]],
    *,
    selected_value: str | None = None,
    components: dict[str, ComponentDef] | None = None,
    component_errors: dict[str, Any] | None = None,
    _call_stack: tuple[str, ...] = (),
) -> list[UINode]:
    """
    Évalue une liste de nœuds AST en dépliant les directives `@for`, `@if` et `use`.
    Isole toute erreur de composant (cycle, syntaxe ou exécution) via un nœud `error_boundary`.
    """
    result: list[UINode] = []

    for node in nodes:
        if node.tag == "@for":
            var_name = str(node.props["var"])
            items = resolve_path(str(node.props["iterable"]), ctx)
            if not isinstance(items, Iterable) or isinstance(items, (str, bytes, dict)):
                continue
            for idx, item in enumerate(items):
                loop_ctx = {**ctx, var_name: item, f"{var_name}_index": idx}
                result.extend(
                    _evaluate_nodes(
                        node.children,
                        loop_ctx,
                        doc_styles,
                        selected_value=selected_value,
                        components=components,
                        component_errors=component_errors,
                        _call_stack=_call_stack,
                    )
                )
            continue

        if node.tag == "@if":
            if eval_condition(str(node.props["condition"]), ctx):
                result.extend(
                    _evaluate_nodes(
                        node.children,
                        ctx,
                        doc_styles,
                        selected_value=selected_value,
                        components=components,
                        component_errors=component_errors,
                        _call_stack=_call_stack,
                    )
                )
            continue

        if node.tag == "use":
            # Résout le nom du composant invoqué (supporte aussi les noms dynamiques)
            comp_name = interpolate(node.text or "", ctx).strip()

            # 1. Protection contre les inclusions récursives infinies (A -> B -> A)
            if comp_name in _call_stack:
                cycle_trace = " -> ".join((*_call_stack, comp_name))
                result.append(
                    _make_error_boundary(
                        f"Cycle de composant détecté : '{comp_name}'",
                        f"Inclusion circulaire interdite : {cycle_trace}",
                    )
                )
                continue

            # 2. Composant en erreur de syntaxe/validation : affichage isolé sans casser l'écran
            if component_errors and comp_name in component_errors:
                err = component_errors[comp_name]
                result.append(
                    _make_error_boundary(
                        f"Erreur dans le composant '{comp_name}'",
                        str(err),
                    )
                )
                continue

            # 3. Composant absent du projet
            comp_def = components.get(comp_name) if components else None
            if comp_def is None:
                result.append(
                    _make_error_boundary(
                        f"Composant introuvable : '{comp_name}'",
                        f"Aucun composant nommé '{comp_name}' n'est défini dans ui/components/.",
                    )
                )
                continue

            # 4. Résolution des props passées à `use` dans un contexte local isolé
            try:
                comp_props: dict[str, Any] = {
                    key: (interpolate(val, ctx) if isinstance(val, str) else val)
                    for key, val in node.props.items()
                }
                local_ctx = {**ctx, **comp_props}
                evaluated = _evaluate_nodes(
                    comp_def.nodes,
                    local_ctx,
                    doc_styles,
                    selected_value=selected_value,
                    components=components,
                    component_errors=component_errors,
                    _call_stack=(*_call_stack, comp_name),
                )
                result.extend(evaluated)
            except Exception as exc:
                # Isole toute erreur d'évaluation inattendue dans le composant
                result.append(
                    _make_error_boundary(
                        f"Erreur d'exécution dans le composant '{comp_name}'",
                        f"{type(exc).__name__}: {exc}",
                    )
                )
            continue

        result.append(
            _evaluate_single_node(
                node,
                ctx,
                doc_styles,
                selected_value=selected_value,
                components=components,
                component_errors=component_errors,
                _call_stack=_call_stack,
            )
        )

    return result


def _evaluate_single_node(
    node: Node,
    ctx: dict[str, Any],
    doc_styles: dict[str, dict[str, Any]],
    *,
    selected_value: str | None = None,
    components: dict[str, ComponentDef] | None = None,
    component_errors: dict[str, Any] | None = None,
    _call_stack: tuple[str, ...] = (),
) -> UINode:
    """Évalue un composant concret et ses enfants en un UINode abstrait."""
    props: dict[str, Any] = {
        key: (interpolate(val, ctx) if isinstance(val, str) else val)
        for key, val in node.props.items()
    }
    # Normalise tous les attributs booléens présents en vrais booléens JSON
    # (en excluant `active` sur `tabs`, qui attend un identifiant d'onglet texte)
    for bool_key in _BOOL_PROP_NAMES:
        if bool_key in node.props and not (node.tag == "tabs" and bool_key == "active"):
            props[bool_key] = _resolve_bool_prop(node.props[bool_key], ctx)

    resolved_text = interpolate(node.text, ctx) if node.text is not None else None
    node_id = str(props["id"]) if "id" in props else None

    # Normalise les valeurs par défaut pour garantir un IR cohérent sur toutes les plateformes
    if node.tag == "icon":
        props["size"] = int(props.get("size", 20))
    elif node.tag == "input":
        props.setdefault("type", "text")
        props.setdefault("required", False)
        props.setdefault("disabled", False)
    elif node.tag == "textarea":
        raw_rows = props.get("rows", 4)
        try:
            props["rows"] = int(raw_rows) if str(raw_rows).strip() else 4
        except (TypeError, ValueError):
            props["rows"] = 4
        props.setdefault("required", False)
        props.setdefault("disabled", False)
    elif node.tag == "select":
        raw_val = props.get("value")
        props["value"] = "" if raw_val is None else str(raw_val)
        props.setdefault("required", False)
        props.setdefault("disabled", False)
    elif node.tag == "button":
        props.setdefault("variant", "secondary")
        props.setdefault("type", "button")
        props.setdefault("disabled", False)
    elif node.tag == "checkbox" or node.tag == "switch":
        props.setdefault("checked", False)
        props.setdefault("disabled", False)
    elif node.tag == "code":
        props["copyable"] = (
            _resolve_bool_prop(node.props["copyable"], ctx)
            if "copyable" in node.props
            else True
        )
        props["language"] = str(props.get("language", "")).strip()
        props["title"] = str(props.get("title", "")).strip()
    elif node.tag == "option":
        label = resolved_text or ""
        opt_value = str(props.get("value", label))
        props["value"] = opt_value
        props.setdefault("disabled", False)
        opt_selected = (
            _resolve_bool_prop(node.props["selected"], ctx)
            if "selected" in node.props
            else False
        )
        props["selected"] = opt_selected or (
            selected_value is not None and opt_value == selected_value
        )
    elif node.tag == "sidebar":
        props.setdefault("width", "md")
        props.setdefault("collapsible", False)
    elif node.tag == "nav_item":
        props.setdefault("active", False)
    elif node.tag == "table":
        props.setdefault("striped", False)
        props.setdefault("hover", False)
        props.setdefault("compact", False)
    elif node.tag == "col":
        props.setdefault("align", "left")
        props.setdefault("width", "auto")
    elif node.tag == "table_row":
        props.setdefault("active", False)
    elif node.tag == "cell":
        props.setdefault("align", "left")
    elif node.tag == "tabs":
        props.setdefault("variant", "underline")
    elif node.tag == "modal":
        props.setdefault("open", False)
        props.setdefault("size", "md")
    elif node.tag == "avatar":
        props.setdefault("size", "md")

    child_selected = (
        str(props["value"]) if node.tag == "select" and "value" in props else None
    )
    children = _evaluate_nodes(
        node.children,
        ctx,
        doc_styles,
        selected_value=child_selected,
        components=components,
        component_errors=component_errors,
        _call_stack=_call_stack,
    )

    # Résout l'onglet actif effectif pour `tabs` et propage `is_active` sur chaque enfant `tab`
    if node.tag == "tabs":
        tab_ids = [
            str(child.props.get("id", child.id or ""))
            for child in children
            if child.type == "tab"
        ]
        requested_active = str(props.get("active", ""))
        active_tab_id = (
            requested_active
            if requested_active in tab_ids
            else (tab_ids[0] if tab_ids else "")
        )
        props["active"] = active_tab_id
        updated_children: list[UINode] = []
        for child in children:
            if child.type == "tab":
                tab_id = str(child.props.get("id", child.id or ""))
                updated_children.append(
                    UINode(
                        type=child.type,
                        id=child.id,
                        text=child.text,
                        props={**child.props, "is_active": (tab_id == active_tab_id)},
                        style=child.style,
                        children=child.children,
                    )
                )
            else:
                updated_children.append(child)
        children = updated_children

    resolved_style = _resolve_node_style(props, doc_styles)

    return UINode(
        type=node.tag,
        id=node_id,
        text=resolved_text,
        props=props,
        style=resolved_style,
        children=children,
    )


def evaluate_screen(
    doc: Document | RealUIProject,
    screen_name: str | None = None,
    context: dict[str, Any] | None = None,
) -> UIScreenIR:
    """
    Point d'entrée universel du cœur Real UI :
    transforme un `Document` ou un `RealUIProject` + un contexte de données
    en `UIScreenIR` pur (zéro HTML, zéro CSS, 100 % sérialisable en JSON).
    """
    ctx = context or {}
    meta = resolve_theme_meta(doc.theme)

    # Police par défaut cohérente avec chaque preset visuel (`material` -> roboto, `linear` -> inter)
    default_font = (
        "roboto"
        if meta["preset"] == "material"
        else ("inter" if meta["preset"] == "linear" else "system")
    )
    resolved_theme: dict[str, Any] = {
        "primary": str(doc.theme.get("primary", "#2563EB")),
        "surface": str(doc.theme.get("surface", "#FFFFFF")),
        "radius": str(doc.theme.get("radius", "md")),
        "font": str(doc.theme.get("font", default_font)),
        "font_mono": str(doc.theme.get("font_mono", "cascadia")),
        **meta,
    }

    # Extrait les métadonnées modulaires si le projet a été chargé depuis `load_project()`
    if isinstance(doc, RealUIProject):
        components = doc.components
        screen_errors = doc.screen_errors
        component_errors = doc.component_errors
        default_screen = doc.default_screen
    else:
        components = {}
        screen_errors = {}
        component_errors = {}
        default_screen = next(iter(doc.screens), None)

    target = screen_name or default_screen

    # Si l'écran ciblé comporte une erreur de syntaxe isolée, on renvoie un IR valide avec error_boundary
    if target is not None and target in screen_errors:
        err = screen_errors[target]
        boundary = _make_error_boundary(
            f"Erreur dans l'écran '{target}' ({err.filename}:{err.line}:{err.col})",
            err.message,
        )
        body_node = UINode(
            type="body",
            props={"layout": "column", "padding": "lg"},
            style={"layout": "column", "padding": "lg"},
            children=[boundary],
        )
        screen_root = UINode(
            type="screen",
            props={"name": target},
            style={},
            children=[body_node],
        )
        return UIScreenIR(
            screen=target,
            theme=resolved_theme,
            styles=dict(doc.styles),
            root=screen_root,
        )

    if not doc.screens or target is None:
        return UIScreenIR(
            screen="",
            theme=resolved_theme,
            styles=dict(doc.styles),
            root=None,
        )

    screen_node = doc.screens.get(target)
    if screen_node is None:
        raise ValueError(f"Écran introuvable : {target!r}")

    root_ui = _evaluate_single_node(
        screen_node,
        ctx,
        doc.styles,
        components=components,
        component_errors=component_errors,
    )
    return UIScreenIR(
        screen=target,
        theme=resolved_theme,
        styles=dict(doc.styles),
        root=root_ui,
    )
