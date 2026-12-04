from __future__ import annotations

import html
import re

from realui.parser import Document, Node, RealUISyntaxError
from realui.styles import RADIUS_SCALE, SHADOW_SCALE, SPACING_SCALE, build_stylesheet

# Icônes SVG embarquées localement (zéro CDN)
ICONS_SVG: dict[str, str] = {
    "user": '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
    "home": '<path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/>',
    "bell": '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
    "check": '<polyline points="20 6 9 17 4 12"/>',
    "search": '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
    "plus": '<path d="M5 12h14"/><path d="M12 5v14"/>',
}

# Correspondance entre les composants .realui et les balises HTML sémantiques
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

# Styles système pour show/hide, toasts, badge de statut dev et overlay d'erreurs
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


def _build_classes_and_inline_style(base_cls: str, node: Node) -> tuple[str, str]:
    """Assemble les classes CSS sémantiques, les styles réutilisables (apply) et les espacements."""
    classes = [base_cls]
    inline: list[str] = []
    props = node.props

    # Application des blocs `style <nom> {}`
    apply_names = str(props.get("apply", "")).split()
    for name in apply_names:
        if re.fullmatch(r"[a-zA-Z0-9_-]+", name):
            classes.append(f"rui-style-{name}")

    # Masquage initial optionnel (hidden=true)
    if props.get("hidden") is True:
        classes.append("rui-hidden")

    # Props sémantiques mappées vers les classes du design system
    if "layout" in props:
        classes.append(f"rui-layout-{_esc(props['layout'])}")
    if "align" in props:
        classes.append(f"rui-align-{_esc(props['align'])}")
    if "size" in props and node.tag != "icon":
        classes.append(f"rui-size-{_esc(props['size'])}")
    if "weight" in props:
        classes.append(f"rui-weight-{_esc(props['weight'])}")
    if "tone" in props:
        classes.append(f"rui-tone-{_esc(props['tone'])}")
    if node.tag == "button":
        variant = str(props.get("variant", "secondary"))
        classes.append(f"rui-btn-{_esc(variant)}")

    # Props de mise en page résolues via les échelles officielles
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


def _render_node(node: Node) -> str:
    """Compile récursivement un nœud AST en balise HTML sécurisée."""
    if node.tag == "icon":
        icon_name = node.text or ""
        size = int(node.props.get("size", 20))
        paths = ICONS_SVG.get(icon_name, "")
        return (
            f'<svg class="rui-icon" width="{size}" height="{size}" viewBox="0 0 24 24" '
            f'fill="none" stroke="currentColor" stroke-width="2" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{paths}</svg>'
        )

    attrs: list[str] = []
    if "id" in node.props:
        attrs.append(f'id="{_esc(node.props["id"])}"')

    if node.tag == "input":
        cls, inline = _build_classes_and_inline_style("rui-input", node)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        input_type = _esc(node.props.get("type", "text"))
        attrs.append(f'type="{input_type}"')
        if "placeholder" in node.props:
            attrs.append(f'placeholder="{_esc(node.props["placeholder"])}"')
        if "value" in node.props:
            attrs.append(f'value="{_esc(node.props["value"])}"')
        return f"<input {' '.join(attrs)} />"

    if node.tag == "button":
        cls, inline = _build_classes_and_inline_style("rui-btn", node)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        attrs.append('type="button"')
        if "action" in node.props:
            attrs.append(f'data-action="{_esc(node.props["action"])}"')
        label = _esc(node.text or "")
        return f"<button {' '.join(attrs)}>{label}</button>"

    html_tag, base_cls = TAG_MAP.get(node.tag, ("div", f"rui-{_esc(node.tag)}"))
    cls, inline = _build_classes_and_inline_style(base_cls, node)
    attrs.append(f'class="{cls}"')
    if inline:
        attrs.append(f'style="{inline}"')
    if node.tag == "screen" and "name" in node.props:
        attrs.append(f'data-screen="{_esc(node.props["name"])}"')

    content_parts: list[str] = []
    if node.text is not None:
        content_parts.append(_esc(node.text))
    for child in node.children:
        content_parts.append(_render_node(child))

    return f"<{html_tag} {' '.join(attrs)}>{''.join(content_parts)}</{html_tag}>"


def compile_screen_fragment(doc: Document, screen_name: str | None = None) -> tuple[str, str]:
    """
    Compile uniquement le HTML de l'écran actif et son CSS complet.
    Utilisé à la fois pour le premier rendu et pour le Hot Reload instantané (HMR).
    """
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
        body_html = _render_node(screen)

    stylesheet = build_stylesheet(doc.theme, doc.styles) + "\n" + RUNTIME_CSS
    return body_html, stylesheet


def compile_document(
    doc: Document | None,
    screen_name: str | None = None,
    page_title: str = "Real UI",
    dev_mode: bool = True,
    initial_error: RealUISyntaxError | None = None,
) -> str:
    """
    Assemble la page HTML complète incluant le conteneur #rui-root,
    l'overlay d'erreur (toujours relié au WebSocket) et le moteur client realui.js.
    """
    if doc is not None and initial_error is None:
        body_html, stylesheet = compile_screen_fragment(doc, screen_name=screen_name)
    else:
        body_html = ""
        stylesheet = RUNTIME_CSS

    # Prépare l'overlay d'erreur dès le chargement initial si le fichier a déjà une faute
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