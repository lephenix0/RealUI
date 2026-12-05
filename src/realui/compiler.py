from __future__ import annotations

import html
import re
from typing import Any

from realui.design import (
    RADIUS_SCALE,
    SHADOW_SCALE,
    SPACING_SCALE,
    build_stylesheet,
    render_icon_svg,
    resolve_theme_meta,
)
from realui.ir import UINode, UIScreenIR, evaluate_screen
from realui.parser import Document, RealUISyntaxError
from realui.project import RealUIProject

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
  font-family: var(--rui-font-mono);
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
  font-family: var(--rui-font-mono);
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


def _build_classes_and_inline_style(
    base_cls: str, tag: str, props: dict[str, Any]
) -> tuple[str, str]:
    """Assemble les classes CSS sémantiques, les styles réutilisables et les espacements."""
    classes = [base_cls]
    inline: list[str] = []

    apply_names = str(props.get("apply", "")).split()
    for name in apply_names:
        if re.fullmatch(r"[a-zA-Z0-9_-]+", name):
            classes.append(f"rui-style-{name}")

    if props.get("hidden") is True:
        classes.append("rui-hidden")
    if props.get("mono") is True:
        classes.append("rui-mono")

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


def render_ir_node_html(node: UINode, *, preset: str = "real") -> str:
    """Adaptateur Web : traduit un UINode abstrait déjà évalué en balise HTML sécurisée."""
    props = node.props
    text = node.text

    if node.type == "error_boundary":
        # Affiche un encart d'erreur isolée sans interrompre le reste de la page
        title_text = _esc(props.get("title", "Erreur Real UI"))
        msg_text = _esc(text or "")
        return (
            '<div class="rui-error-boundary" role="alert">'
            f'<div class="rui-error-boundary-title">{title_text}</div>'
            f'<p class="rui-error-boundary-msg">{msg_text}</p>'
            "</div>"
        )

    if node.type == "icon":
        return render_icon_svg(
            name=text or "",
            size=int(props.get("size", 20)),
            preset=preset,
        )

    attrs: list[str] = []
    if node.id is not None and node.type != "checkbox":
        attrs.append(f'id="{_esc(node.id)}"')

    if node.type == "label":
        cls, inline = _build_classes_and_inline_style("rui-label", node.type, props)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        if "for" in props:
            attrs.append(f'for="{_esc(props["for"])}"')
        return f"<label {' '.join(attrs)}>{_esc(text or '')}</label>"

    if node.type == "input":
        cls, inline = _build_classes_and_inline_style("rui-input", node.type, props)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        attrs.append(f'type="{_esc(props.get("type", "text"))}"')
        if "placeholder" in props:
            attrs.append(f'placeholder="{_esc(props["placeholder"])}"')
        if "value" in props:
            attrs.append(f'value="{_esc(props["value"])}"')
        return f"<input {' '.join(attrs)} />"

    if node.type == "textarea":
        cls, inline = _build_classes_and_inline_style("rui-textarea", node.type, props)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        if "placeholder" in props:
            attrs.append(f'placeholder="{_esc(props["placeholder"])}"')
        if "rows" in props:
            attrs.append(f'rows="{int(props["rows"])}"')
        return f"<textarea {' '.join(attrs)}>{_esc(props.get('value', ''))}</textarea>"

    if node.type == "select":
        cls, inline = _build_classes_and_inline_style("rui-select", node.type, props)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        options_html = "".join(
            render_ir_node_html(child, preset=preset) for child in node.children
        )
        return f"<select {' '.join(attrs)}>{options_html}</select>"

    if node.type == "option":
        opt_value = str(props.get("value", text or ""))
        sel_attr = " selected" if props.get("selected") is True else ""
        return f'<option value="{_esc(opt_value)}"{sel_attr}>{_esc(text or "")}</option>'

    if node.type == "checkbox":
        cls, inline = _build_classes_and_inline_style("rui-checkbox", node.type, props)
        wrapper_attrs = [f'class="{cls}"']
        if inline:
            wrapper_attrs.append(f'style="{inline}"')

        input_attrs = ['type="checkbox"']
        if node.id is not None:
            input_attrs.append(f'id="{_esc(node.id)}"')
        if props.get("checked") is True:
            input_attrs.append("checked")

        return (
            f"<label {' '.join(wrapper_attrs)}>"
            f"<input {' '.join(input_attrs)} />"
            f"<span>{_esc(text or '')}</span>"
            f"</label>"
        )

    if node.type == "button":
        cls, inline = _build_classes_and_inline_style("rui-btn", node.type, props)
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
        return f"<button {' '.join(attrs)}>{_esc(text or '')}</button>"

    html_tag, base_cls = TAG_MAP.get(node.type, ("div", f"rui-{_esc(node.type)}"))
    cls, inline = _build_classes_and_inline_style(base_cls, node.type, props)
    attrs.append(f'class="{cls}"')
    if inline:
        attrs.append(f'style="{inline}"')
    if node.type == "screen" and "name" in props:
        attrs.append(f'data-screen="{_esc(props["name"])}"')

    content_parts: list[str] = []
    if text is not None:
        content_parts.append(_esc(text))
    for child in node.children:
        content_parts.append(render_ir_node_html(child, preset=preset))

    return f"<{html_tag} {' '.join(attrs)}>{''.join(content_parts)}</{html_tag}>"


def render_screen_html(screen_ir: UIScreenIR) -> tuple[str, str]:
    """Rend un UIScreenIR abstrait en fragment (HTML, CSS) pour le navigateur."""
    if screen_ir.root is None:
        body_html = (
            '<main class="rui-body" style="padding:2rem">'
            "<p>Aucun écran défini dans le fichier .realui.</p></main>"
        )
    else:
        preset = str(screen_ir.theme.get("preset", "real"))
        body_html = render_ir_node_html(screen_ir.root, preset=preset)

    stylesheet = build_stylesheet(screen_ir.theme, screen_ir.styles) + "\n" + RUNTIME_CSS
    return body_html, stylesheet


def compile_screen_fragment(
    doc: Document | RealUIProject,
    screen_name: str | None = None,
    context: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """Évalue l'AST (fichier unique ou projet modulaire) vers l'IR universel puis le rend en HTML/CSS."""
    screen_ir = evaluate_screen(doc, screen_name=screen_name, context=context)
    return render_screen_html(screen_ir)


def compile_document(
    doc: Document | RealUIProject | None,
    screen_name: str | None = None,
    page_title: str = "Real UI",
    dev_mode: bool = True,
    initial_error: RealUISyntaxError | None = None,
    context: dict[str, Any] | None = None,
    csp_nonce: str | None = None,
) -> str:
    """Assemble la page HTML complète incluant favicon SVG, preset, densité et mode clair/sombre."""
    if doc is not None and initial_error is None:
        meta = resolve_theme_meta(doc.theme)
        body_html, stylesheet = compile_screen_fragment(
            doc, screen_name=screen_name, context=context
        )
    else:
        meta = {"preset": "real", "mode": "auto", "density": "comfortable"}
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

    nonce_attr = f' nonce="{_esc(csp_nonce)}"' if csp_nonce else ""
    theme_init_script = (
        f"<script{nonce_attr}>"
        "try{var t=localStorage.getItem('rui-theme');"
        "if(t==='light'||t==='dark'){document.documentElement.dataset.theme=t;}}"
        "catch(e){}"
        "</script>"
    )

    return f"""<!DOCTYPE html>
<html lang="fr" data-preset="{_esc(meta['preset'])}" data-density="{_esc(meta['density'])}" data-theme="{_esc(meta['mode'])}" data-theme-mode="{_esc(meta['mode'])}">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <link rel="icon" type="image/svg+xml" href="/_realui/logo.svg" />
  <title>{_esc(page_title)}</title>
  {theme_init_script}
  <style id="rui-styles">{stylesheet}</style>
</head>
<body>
  <div id="rui-root">{body_html}</div>
  <div id="rui-toast-container"></div>
  <div id="rui-offline-banner" class="rui-offline-banner rui-hidden" role="status" aria-live="polite">
    <span class="rui-offline-dot"></span>
    <span id="rui-offline-text">Connexion interrompue — reconnexion automatique...</span>
  </div>
  {dev_badge}
  <div id="rui-error-overlay" class="{overlay_class}">
    <div class="rui-error-box">
      <span id="rui-error-tag" class="rui-error-tag">REAL UI SYNTAX ERROR</span>
      <div id="rui-error-loc" class="rui-error-loc">{err_loc}</div>
      <div id="rui-error-msg" class="rui-error-msg">{err_msg}</div>
    </div>
  </div>
  <script src="/_realui/realui.js" data-dev="{str(dev_mode).lower()}"{nonce_attr}></script>
</body>
</html>"""