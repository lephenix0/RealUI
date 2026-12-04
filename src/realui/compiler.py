from __future__ import annotations

import html
import re
from collections.abc import Iterable
from typing import Any

from realui.parser import Document, Node, RealUISyntaxError
from realui.styles import RADIUS_SCALE, SHADOW_SCALE, SPACING_SCALE, build_stylesheet

# Expression régulière pour les interpolations {variable} ou {item.champ}
INTERP_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_.]*)\}")

# Icônes SVG embarquées localement (zéro CDN)
ICONS_SVG: dict[str, str] = {
    "user": '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
    "home": '<path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/>',
    "bell": '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
    "check": '<polyline points="20 6 9 17 4 12"/>',
    "search": '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
    "plus": '<path d="M5 12h14"/><path d="M12 5v14"/>',
    "arrow-left": '<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>',
    "trash": '<path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/>',
}

TAG_MAP: dict[str, tuple[str, str]] = {
    "screen": ("section", "rui-screen"),
    "header": ("header", "rui-header"),
    "body": ("main", "rui-body"),
    "card": ("div", "rui-card"),
    "row": ("div", "rui-row"),
    "column": ("div", "rui-column"),
    "title": ("h1", "rui-title"),
    "text": ("p", "rui-text"),
    "badge": ("span", "rui-badge"),
}

RUNTIME_CSS = """
.rui-hidden { display: none !important; }
#rui-toast-container {
  position: fixed;
  top: 1rem;
  right: 1rem;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  z-index: 9998;
}
.rui-toast {
  padding: 0.75rem 1rem;
  border-radius: 8px;
  font-size: 0.9rem;
  font-weight: 500;
  background: #1e293b;
  color: #f8fafc;
  border: 1px solid #334155;
  box-shadow: 0 8px 20px rgba(0, 0, 0, 0.25);
  animation: ruiFadeIn 0.15s ease-out;
}
.rui-toast-success { border-left: 4px solid #22c55e; }
.rui-toast-error { border-left: 4px solid #ef4444; }
.rui-toast-info { border-left: 4px solid #3b82f6; }
#rui-dev-badge {
  position: fixed;
  bottom: 0.85rem;
  right: 0.85rem;
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  padding: 0.35rem 0.75rem;
  border-radius: 9999px;
  font-size: 0.75rem;
  font-weight: 600;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  background: rgba(15, 23, 42, 0.9);
  color: #e2e8f0;
  border: 1px solid #334155;
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.25);
  z-index: 9997;
}
.rui-dot { width: 8px; height: 8px; border-radius: 9999px; background: #22c55e; }
.rui-dot-warn { background: #f59e0b; }
.rui-dot-err { background: #ef4444; }
#rui-error-overlay {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.95);
  color: #f8fafc;
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: 3rem 1.5rem;
  z-index: 9999;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}
#rui-error-overlay.rui-hidden { display: none !important; }
.rui-error-box {
  max-width: 780px;
  width: 100%;
  background: #1e293b;
  border-left: 4px solid #ef4444;
  padding: 1.5rem;
  border-radius: 8px;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.4);
}
.rui-error-tag {
  display: inline-block;
  background: #ef4444;
  color: #ffffff;
  padding: 0.2rem 0.6rem;
  border-radius: 4px;
  font-size: 0.8rem;
  font-weight: 700;
}
.rui-error-loc { color: #94a3b8; margin-top: 0.75rem; font-size: 0.9rem; }
.rui-error-msg { font-size: 1.05rem; margin-top: 1rem; color: #fca5a5; white-space: pre-wrap; }
@keyframes ruiFadeIn {
  from { opacity: 0; transform: translateY(-6px); }
  to { opacity: 1; transform: translateY(0); }
}
"""


def _esc(value: object) -> str:
    """Échappe systématiquement les chaînes pour prévenir les failles XSS."""
    return html.escape(str(value), quote=True)


def _resolve_path(path: str, ctx: dict[str, Any]) -> Any:
    """
    Résout un chemin de données (ex: 'task.title' ou 'user.profile.name')
    sur des dictionnaires ou des objets/dataclasses Python.
    """
    parts = path.split(".")
    current: Any = ctx
    for part in parts:
        if current is None:
            return None
        if isinstance(current, dict):
            current = current.get(part)
        elif hasattr(current, part):
            current = getattr(current, part)
        else:
            return None
    return current


def _interpolate(text: str, ctx: dict[str, Any]) -> str:
    """Remplace les expressions {variable} par leurs valeurs issues du contexte."""
    if "{" not in text:
        return text

    def _replace(match: re.Match[str]) -> str:
        val = _resolve_path(match.group(1), ctx)
        return "" if val is None else str(val)

    return INTERP_RE.sub(_replace, text)


def _eval_condition(condition: str, ctx: dict[str, Any]) -> bool:
    """Évalue une condition @if : `var`, `not var`, `empty(var)` ou `not empty(var)`."""
    expr = condition.strip()
    negated = False
    if expr.startswith("not "):
        negated = True
        expr = expr[4:].strip()

    if expr.startswith("empty(") and expr.endswith(")"):
        inner_path = expr[6:-1].strip()
        val = _resolve_path(inner_path, ctx)
        result = not bool(val)
    else:
        val = _resolve_path(expr, ctx)
        result = bool(val)

    return not result if negated else result


def _resolve_props(props: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    """Résout les interpolations {var} dans tous les attributs textuels d'un nœud."""
    return {
        key: (_interpolate(val, ctx) if isinstance(val, str) else val)
        for key, val in props.items()
    }


def _build_classes_and_inline_style(
    base_cls: str, tag: str, props: dict[str, Any]
) -> tuple[str, str]:
    """Assemble les classes CSS sémantiques, les styles réutilisables (apply) et les espacements."""
    classes = [base_cls]
    inline: list[str] = []

    apply_names = str(props.get("apply", "")).split()
    for name in apply_names:
        if re.fullmatch(r"[a-zA-Z0-9_-]+", name):
            classes.append(f"rui-style-{name}")

    if props.get("hidden") is True:
        classes.append("rui-hidden")

    if "layout" in props:
        classes.append(f"rui-layout-{_esc(props['layout'])}")
    if "align" in props:
        classes.append(f"rui-align-{_esc(props['align'])}")
    if "size" in props and tag != "icon":
        classes.append(f"rui-size-{_esc(props['size'])}")
    if "weight" in props:
        classes.append(f"rui-weight-{_esc(props['weight'])}")
    if "tone" in props:
        classes.append(f"rui-tone-{_esc(props['tone'])}")
    if tag == "button":
        variant = str(props.get("variant", "secondary"))
        classes.append(f"rui-btn-{_esc(variant)}")
    if tag == "badge" and "variant" in props:
        classes.append(f"rui-badge-{_esc(props['variant'])}")

    if "padding" in props:
        val = SPACING_SCALE.get(str(props["padding"]))
        if val:
            inline.append(f"padding:{val}")
    if "gap" in props and isinstance(props["gap"], int):
        inline.append(f"gap:{props['gap'] * 0.25}rem")
    if "shadow" in props:
        val = SHADOW_SCALE.get(str(props["shadow"]))
        if val:
            inline.append(f"box-shadow:{val}")
    if "rounded" in props:
        val = RADIUS_SCALE.get(str(props["rounded"]))
        if val:
            inline.append(f"border-radius:{val}")

    return " ".join(classes), ";".join(inline)


def _render_node(
    node: Node,
    ctx: dict[str, Any],
    *,
    selected_value: str | None = None,
) -> str:
    """Compile récursivement un nœud AST (ou une directive @for/@if) en HTML sécurisé."""
    # Directive de boucle : @for var in iterable { ... }
    if node.tag == "@for":
        var_name = str(node.props["var"])
        iterable_path = str(node.props["iterable"])
        items = _resolve_path(iterable_path, ctx)
        if not isinstance(items, Iterable) or isinstance(items, (str, bytes, dict)):
            return ""
        chunks: list[str] = []
        for idx, item in enumerate(items):
            loop_ctx = {**ctx, var_name: item, f"{var_name}_index": idx}
            for child in node.children:
                chunks.append(_render_node(child, loop_ctx, selected_value=selected_value))
        return "".join(chunks)

    # Directive conditionnelle : @if condition { ... }
    if node.tag == "@if":
        condition = str(node.props["condition"])
        if not _eval_condition(condition, ctx):
            return ""
        return "".join(
            _render_node(child, ctx, selected_value=selected_value)
            for child in node.children
        )

    props = _resolve_props(node.props, ctx)
    resolved_text = _interpolate(node.text, ctx) if node.text is not None else None

    if node.tag == "icon":
        icon_name = resolved_text or ""
        size = int(props.get("size", 20))
        paths = ICONS_SVG.get(icon_name, "")
        return (
            f'<svg class="rui-icon" width="{size}" height="{size}" viewBox="0 0 24 24" '
            f'fill="none" stroke="currentColor" stroke-width="2" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{paths}</svg>'
        )

    attrs: list[str] = []
    if "id" in props and node.tag != "checkbox":
        attrs.append(f'id="{_esc(props["id"])}"')

    if node.tag == "label":
        cls, inline = _build_classes_and_inline_style("rui-label", node.tag, props)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        if "for" in props:
            attrs.append(f'for="{_esc(props["for"])}"')
        return f"<label {' '.join(attrs)}>{_esc(resolved_text or '')}</label>"

    if node.tag == "input":
        cls, inline = _build_classes_and_inline_style("rui-input", node.tag, props)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        attrs.append(f'type="{_esc(props.get("type", "text"))}"')
        if "placeholder" in props:
            attrs.append(f'placeholder="{_esc(props["placeholder"])}"')
        if "value" in props:
            attrs.append(f'value="{_esc(props["value"])}"')
        return f"<input {' '.join(attrs)} />"

    if node.tag == "textarea":
        cls, inline = _build_classes_and_inline_style("rui-textarea", node.tag, props)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        if "placeholder" in props:
            attrs.append(f'placeholder="{_esc(props["placeholder"])}"')
        if "rows" in props:
            attrs.append(f'rows="{int(props["rows"])}"')
        return f"<textarea {' '.join(attrs)}>{_esc(props.get('value', ''))}</textarea>"

    if node.tag == "select":
        cls, inline = _build_classes_and_inline_style("rui-select", node.tag, props)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        default_val = str(props["value"]) if "value" in props else None
        options_html = "".join(
            _render_node(child, ctx, selected_value=default_val)
            for child in node.children
        )
        return f"<select {' '.join(attrs)}>{options_html}</select>"

    if node.tag == "option":
        label = resolved_text or ""
        opt_value = str(props.get("value", label))
        is_selected = bool(props.get("selected", False)) or (
            selected_value is not None and opt_value == selected_value
        )
        sel_attr = " selected" if is_selected else ""
        return f'<option value="{_esc(opt_value)}"{sel_attr}>{_esc(label)}</option>'

    if node.tag == "checkbox":
        cls, inline = _build_classes_and_inline_style("rui-checkbox", node.tag, props)
        wrapper_attrs = [f'class="{cls}"']
        if inline:
            wrapper_attrs.append(f'style="{inline}"')

        input_attrs = ['type="checkbox"']
        if "id" in props:
            input_attrs.append(f'id="{_esc(props["id"])}"')
        if props.get("checked") is True:
            input_attrs.append("checked")

        return (
            f"<label {' '.join(wrapper_attrs)}>"
            f"<input {' '.join(input_attrs)} />"
            f"<span>{_esc(resolved_text or '')}</span>"
            f"</label>"
        )

    if node.tag == "button":
        cls, inline = _build_classes_and_inline_style("rui-btn", node.tag, props)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        attrs.append('type="button"')
        if "action" in props:
            attrs.append(f'data-action="{_esc(props["action"])}"')
        if "arg" in props:
            attrs.append(f'data-arg="{_esc(props["arg"])}"')
        if "navigate" in props:
            attrs.append(f'data-navigate="{_esc(props["navigate"])}"')
        return f"<button {' '.join(attrs)}>{_esc(resolved_text or '')}</button>"

    html_tag, base_cls = TAG_MAP.get(node.tag, ("div", f"rui-{_esc(node.tag)}"))
    cls, inline = _build_classes_and_inline_style(base_cls, node.tag, props)
    attrs.append(f'class="{cls}"')
    if inline:
        attrs.append(f'style="{inline}"')
    if node.tag == "screen" and "name" in props:
        attrs.append(f'data-screen="{_esc(props["name"])}"')

    content_parts: list[str] = []
    if resolved_text is not None:
        content_parts.append(_esc(resolved_text))
    for child in node.children:
        content_parts.append(_render_node(child, ctx))

    return f"<{html_tag} {' '.join(attrs)}>{''.join(content_parts)}</{html_tag}>"


def compile_screen_fragment(
    doc: Document,
    screen_name: str | None = None,
    context: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """
    Compile l'écran actif avec le contexte de données fourni (ui.state + session.state).
    Utilisé pour le rendu initial, session.render(), la navigation et le Hot Reload.
    """
    ctx = context or {}
    if not doc.screens:
        body_html = (
            '<main class="rui-body" style="padding:2rem">'
            "<p>Aucun écran défini dans le fichier .realui.</p></main>"
        )
    else:
        target = screen_name or next(iter(doc.screens))
        screen = doc.screens.get(target)
        if screen is None:
            raise ValueError(f"Écran introuvable : {target!r}")
        body_html = _render_node(screen, ctx)

    stylesheet = build_stylesheet(doc.theme, doc.styles) + "\n" + RUNTIME_CSS
    return body_html, stylesheet


def compile_document(
    doc: Document | None,
    screen_name: str | None = None,
    page_title: str = "Real UI",
    dev_mode: bool = True,
    initial_error: RealUISyntaxError | None = None,
    context: dict[str, Any] | None = None,
) -> str:
    """Assemble la page HTML complète incluant #rui-root, l'overlay d'erreur et realui.js."""
    if doc is not None and initial_error is None:
        body_html, stylesheet = compile_screen_fragment(
            doc, screen_name=screen_name, context=context
        )
    else:
        body_html = ""
        stylesheet = RUNTIME_CSS

    overlay_class = "" if initial_error else "rui-hidden"
    err_loc = (
        f"{_esc(initial_error.filename)} — ligne {initial_error.line}, colonne {initial_error.col}"
        if initial_error
        else ""
    )
    err_msg = _esc(initial_error.message) if initial_error else ""

    dev_badge = (
        '<div id="rui-dev-badge"><span id="rui-dev-dot" class="rui-dot"></span>'
        '<span id="rui-dev-label">Connexion...</span></div>'
        if dev_mode
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{_esc(page_title)}</title>
  <style id="rui-styles">{stylesheet}</style>
</head>
<body>
  <div id="rui-root">{body_html}</div>
  <div id="rui-toast-container"></div>
  {dev_badge}
  <div id="rui-error-overlay" class="{overlay_class}">
    <div class="rui-error-box">
      <span id="rui-error-tag" class="rui-error-tag">REAL UI SYNTAX ERROR</span>
      <div id="rui-error-loc" class="rui-error-loc">{err_loc}</div>
      <div id="rui-error-msg" class="rui-error-msg">{err_msg}</div>
    </div>
  </div>
  <script src="/_realui/realui.js" data-dev="{str(dev_mode).lower()}"></script>
</body>
</html>"""